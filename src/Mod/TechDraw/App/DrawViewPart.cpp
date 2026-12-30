/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
 *   Copyright (c) 2013 Luke Parry <l.parry@warwick.ac.uk>                 *
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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

//===========================================================================
// DrawViewPart overview
//===========================================================================
//
// 1) get the shapes from the source objects
// 2) center, scale and rotate the shapes
// 3) project the shape using the OCC HLR algorithms
// 4) add cosmetic and other objects that don't participate in hlr
// 5) find the closed regions (faces) in the edges returned by hlr
// everything else is mostly providing services to other objects, such as the
// actual drawing routines in Gui

#include "PreCompiled.h"

#include <BRepBuilderAPI_MakeVertex.hxx>

#include <atomic>
#include <cctype>
#include <mutex>
#include <cstring>

#include "TechDrawParams.h"

#ifndef _PreComp_
#include <Standard_Version.hxx>
#include <BRepAlgo_NormalProjection.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <BRepBndLib.hxx>
#include <BRepClass_FaceClassifier.hxx>
#include <BRepAlgoAPI_Common.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepTools.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <Bnd_Box.hxx>
#include <HLRAlgo_Projector.hxx>
#include <QCoreApplication>
#include <QTimer>
#include <QStringList>
#include <QtConcurrentRun>
#include <ShapeAnalysis.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS_Vertex.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Ax2.hxx>
#include <gp_Dir.hxx>
#include <gp_Pln.hxx>
#include <gp_Pnt.hxx>
#include <algorithm>
#include <cmath>
#include <sstream>
#endif

#include <chrono>

#include <set>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObserver.h>
#include <App/GeoFeature.h>
#include <App/GeoFeatureGroupExtension.h>
#include <App/RecomputeHook.h>
#include <App/WorkerRecompute.h>
#include <App/ShuttingDown.h>
#include <App/Transactions.h>
#include <App/WriteScope.h>
#include <Base/BoundBox.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Parameter.h>
#include <Base/Sequencer.h>
#include <Base/Tools.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/Part/App/PropertyTopoShape.h>
#include <Mod/Part/App/WireJoiner.h>

#include "Cosmetic.h"
#include "DimensionReferences.h"
#include "CenterLine.h"
#include "DrawGeomHatch.h"
#include "DrawHatch.h"
#include "DrawPage.h"
#include "DrawProjectSplit.h"
#include "DrawUtil.h"
#include "DrawViewBalloon.h"
#include "DrawViewDetail.h"
#include "DrawViewDimension.h"
#include "DrawViewPart.h"
#include "StartMaking.h"
#include "MakingProgress.h"
#include "DrawViewPartPy.h"// generated from DrawViewPartPy.xml
#include "DrawViewSection.h"
#include "EdgeWalker.h"
#include "Geometry.h"
#include "GeometryObject.h"
#include "ShapeExtractor.h"
#include "Preferences.h"
#include "ShapeUtils.h"

using namespace TechDraw;
using DU = DrawUtil;

PROPERTY_SOURCE_WITH_EXTENSIONS(TechDraw::DrawViewPart, TechDraw::DrawView)

DrawViewPart::DrawViewPart(void)
{
    static const char* group = "Projection";
    static const char* sgroup = "HLR Parameters";
    m_handleFaces = false;

    CosmeticExtension::initExtension(this);

    //properties that affect Geometry
    ADD_PROPERTY_TYPE(Source, (nullptr), group, App::Prop_None, "3D Shape to view");
    Source.setScope(App::LinkScope::Global);
    Source.setAllowExternal(true);
    ADD_PROPERTY_TYPE(XSource, (nullptr), group, App::Prop_None, "External 3D Shape to view");

    ADD_PROPERTY_TYPE(Direction, (0.0, -1.0, 0.0), group, App::Prop_None,
                      "Projection Plane normal. The direction you are looking from.");
    ADD_PROPERTY_TYPE(XDirection, (0.0, 0.0, 0.0), group, App::Prop_None,
                      "Projection Plane X Axis in R3. Rotates/Mirrors View");
    ADD_PROPERTY_TYPE(Perspective, (false), group, App::Prop_None,
                      "Perspective(true) or Orthographic(false) projection");
    ADD_PROPERTY_TYPE(Focus, (Preferences::getPreferenceGroup("General")->GetFloat("FocusDistance", TechDraw::TechDrawParams::defaultFocusDistance())),
                    group, App::Prop_None, "Perspective view focus distance");

    //properties that control HLR algo
    ADD_PROPERTY_TYPE(CoarseView, (Preferences::coarseView()),
        sgroup, App::Prop_None, "Coarse View on/off");
    ADD_PROPERTY_TYPE(UseWireJoiner, (true), sgroup, App::Prop_None,
                      "Every closed area of this view is a face you can select or hatch, with\n"
                      "any area inside it cut out as a hole. Off: each closed outline is a\n"
                      "face and nothing is cut out. On for new views; views from older files\n"
                      "keep it off so their faces stay as they were. Turn it on for such a view\n"
                      "to get every area as a face; this can renumber its faces, so check its\n"
                      "hatches and face dimensions.");
    ADD_PROPERTY_TYPE(SmoothVisible, (Preferences::getPreferenceGroup("HLR")->GetBool("SmoothViz", TechDraw::TechDrawParams::defaultSmoothViz())),
        sgroup, App::Prop_None, "Show Visible Smooth lines");
    ADD_PROPERTY_TYPE(SeamVisible, (Preferences::getPreferenceGroup("HLR")->GetBool("SeamViz", TechDraw::TechDrawParams::defaultSeamViz())),
        sgroup, App::Prop_None,
                      "Show Visible Seam lines");
    ADD_PROPERTY_TYPE(IsoVisible, (Preferences::getPreferenceGroup("HLR")->GetBool("IsoViz", TechDraw::TechDrawParams::defaultIsoViz())),
        sgroup, App::Prop_None, "Show Visible Iso u, v lines");
    ADD_PROPERTY_TYPE(HardHidden, (Preferences::getPreferenceGroup("HLR")->GetBool("HardHid", TechDraw::TechDrawParams::defaultHardHid())),
        sgroup, App::Prop_None, "Show Hidden Hard lines");
    ADD_PROPERTY_TYPE(SmoothHidden, (Preferences::getPreferenceGroup("HLR")->GetBool("SmoothHid", TechDraw::TechDrawParams::defaultSmoothHid())),
        sgroup, App::Prop_None, "Show Hidden Smooth lines");
    ADD_PROPERTY_TYPE(SeamHidden, (Preferences::getPreferenceGroup("HLR")->GetBool("SeamHid", TechDraw::TechDrawParams::defaultSeamHid())),
        sgroup, App::Prop_None, "Show Hidden Seam lines");
    ADD_PROPERTY_TYPE(IsoHidden, (Preferences::getPreferenceGroup("HLR")->GetBool("IsoHid", TechDraw::TechDrawParams::defaultIsoHid())),
        sgroup, App::Prop_None, "Show Hidden Iso u, v lines");
    // the HLR page stores the count with a spin box, an Int; this read a Bool, which is
    // another entry of the group, so a new view had no iso lines whatever the page said
    ADD_PROPERTY_TYPE(IsoCount, (Preferences::getPreferenceGroup("HLR")->GetInt("IsoCount", TechDraw::TechDrawParams::defaultIsoCount())),
        sgroup, App::Prop_None, "Number of iso parameters lines");

    ADD_PROPERTY_TYPE(ScrubCount, (Preferences::scrubCount()), sgroup, App::Prop_None,
                      "The number of times FreeCAD should try to clean the HLR result.");

    static const char* ugroup = "Shaded Underlay";
    ADD_PROPERTY_TYPE(Shaded, (false), ugroup, App::Prop_None,
                      "Draw a shaded raster underlay beneath the projected edges");
    ADD_PROPERTY_TYPE(UnderlayImage, (nullptr), ugroup,
                      App::PropertyType(App::Prop_Output | App::Prop_ReadOnly),
                      "The captured shaded underlay image");
    ADD_PROPERTY_TYPE(UnderlayResolution, (10.0), ugroup, App::Prop_None,
                      "Underlay capture density in pixels per page mm");
    ADD_PROPERTY_TYPE(UnderlayRect, (0.0), ugroup,
                      App::PropertyType(App::Prop_Output | App::Prop_Hidden),
                      "Registration rect [x, y, w, h] of the underlay in view coordinates (mm)");

    // The projection this view last made, kept so that reopening the
    // document does not have to make it again.  Registered by hand because
    // ADD_PROPERTY_TYPE assigns a default value first and a stored
    // projection has none -- it starts empty and is filled by a projection.
    ProjectedGeometry.setContainer(this);
    propertyData.addProperty(static_cast<App::PropertyContainer*>(this), "ProjectedGeometry",
                             &ProjectedGeometry, group,
                             App::PropertyType(App::Prop_Output | App::Prop_Hidden),
                             "The geometry the last projection produced");
    ADD_PROPERTY_TYPE(GeometryRevision, (0), group,
                      App::PropertyType(App::Prop_Output | App::Prop_Hidden | App::Prop_ReadOnly
                                        | App::Prop_NoPersist | App::Prop_NoRecompute),
                      "Goes up each time this view's drawing is replaced, so the page draws it "
                      "again. Not saved.");
    // a count of repaints, not a change of the document
    GeometryRevision.setStatus(App::Property::NoModify, true);

    //initialize bbox to non-garbage
    bbox = Base::BoundBox3d(Base::Vector3d(0.0, 0.0, 0.0), 0.0);
}

DrawViewPart::~DrawViewPart()
{
    abortMakeGeometry();
    removeAllReferencesFromGeom();
}

namespace
{
//! A making the user cancelled: said on the view the way a late warning is
//! (its tool tip, and one line in the report view; no dialog), and the view
//! marked for the next recompute to make it again -- touched once the
//! document is done with any recompute running now, which would otherwise
//! take the mark for itself
void cancelledMaking(DrawViewPart* view, const std::string& why)
{
    view->reportLateWarning(why);
    const App::DocumentObjectT ref(view);
    auto touchIt = [ref]() {
        auto self = dynamic_cast<DrawViewPart*>(ref.getObject());
        if (self && self->isAttachedToDocument() && !self->isTouched()) {
            self->touch();
        }
    };
    if (view->getDocument()->testStatus(App::Document::Recomputing)) {
        QTimer::singleShot(0, touchIt);
    }
    else {
        touchIt();
    }
}
}  // namespace

void DrawViewPart::abortMakeGeometry()
{
    if (m_progress) {
        m_progress->setCanceled(true);
        m_progress.reset();
    }
    m_hlrWatcher.reset();
    m_faceWatcher.reset();
    waitingForHlr(false);
    waitingForFaces(false);
}

//! returns a compound of all the shapes from the DocumentObjects in the Source &
//!  XSource property lists
Part::TopoShape DrawViewPart::getSourceShape(bool fuse) const
{
//    Base::Console().Message("DVP::getSourceShape()\n");
    const std::vector<App::DocumentObject*>& links = getAllSources();
    if (links.empty()) {
        return Part::TopoShape();
    }
    if (fuse) {
        return ShapeExtractor::getShapesFused(links);
    }
    return ShapeExtractor::getShapes(links);
}

//! deliver a shape appropriate for making a detail view based on this view
//! TODO: why does dvp do the thinking for detail, but section picks its own
//! version of the shape?  Should we have a getShapeForSection?
TopoDS_Shape DrawViewPart::getShapeForDetail() const
{
    return ShapeUtils::rotateShape(getSourceShape(true), getProjectionCS(), Rotation.getValue())
        .getShape();
}

bool DrawViewPart::getShapeForDetailFrame(gp_Trsf& frame) const
{
    // getShapeForDetail rotates the (global-frame) source shape by
    // +Rotation about the projection CS axis; the frame back is the
    // inverse rotation.
    frame = gp_Trsf();
    if (!DrawUtil::fpCompare(Rotation.getValue(), 0.0)) {
        frame.SetRotation(getProjectionCS().Axis(), -Rotation.getValue() * M_PI / 180.0);
    }
    return true;
}

//! combine the regular links and xlinks into a single list
std::vector<App::DocumentObject*> DrawViewPart::getAllSources() const
{
    //    Base::Console().Message("DVP::getAllSources()\n");
    std::vector<App::DocumentObject*> links = Source.getValues();
    std::vector<App::DocumentObject*> xLinks = XSource.getValues();

    std::vector<App::DocumentObject*> result = links;
    if (!xLinks.empty()) {
        result.insert(result.end(), xLinks.begin(), xLinks.end());
    }
    return result;
}

namespace
{
/// Where the container of \a obj stands in the document, all of them
Base::Placement containerPlacement(const App::DocumentObject* obj)
{
    auto group = App::GeoFeatureGroupExtension::getGroupOfObject(obj);
    auto ext = group ? group->getExtensionByType<App::GeoFeatureGroupExtension>(true) : nullptr;
    return ext ? ext->globalGroupPlacement() : Base::Placement();
}
}  // namespace

Base::Placement DrawViewPart::getDrawnPlacement(const App::DocumentObject& obj) const
{
    for (auto source : getAllSources()) {
        if (!source) {
            continue;
        }
        App::DocumentObject* base = source->getLinkedObject(true);
        if (!base) {
            continue;
        }
        if (&obj != source && &obj != base && !obj.isInInListRecursive(base)) {
            continue;
        }
        const Base::Placement container = containerPlacement(base).inverse();
        if (base == source) {
            return container;
        }
        // By a Link: from where its object's own shape is put to where the
        // Link puts it
        return Part::Feature::getTopoShape(source).getPlacement()
            * Part::Feature::getTopoShape(base).getPlacement().inverse() * container;
    }
    return {};
}

//! pick vertex objects out of the Source properties and
//! add them directly to the geometry without going through HLR
void DrawViewPart::addPoints()
{
    if (!m_geometryObject)
        return;

//    Base::Console().Message("DVP::addPoints()\n");
    // get all the 2d shapes in the sources, then pick through them for vertices.
    std::vector<Part::TopoShape> shapes = ShapeExtractor::getShapes2d(getAllSources());
    for (auto& ts : shapes) {
        const TopoDS_Shape& s = ts.getShape();
        if (s.ShapeType() == TopAbs_VERTEX) {
            gp_Pnt gp = BRep_Tool::Pnt(TopoDS::Vertex(s));
            Base::Vector3d vp(gp.X(), gp.Y(), gp.Z());
            vp = vp - m_saveCentroid;
            //need to offset the point to match the big projection
            Base::Vector3d projected = projectPoint(vp * getScale());
            TechDraw::VertexPtr v1(std::make_shared<TechDraw::Vertex>(projected));
            // no geometry object yet (port of upstream 4051ed9d4d)
            if (m_geometryObject) {
                m_geometryObject->addVertex(v1);
            }
        }
    }
}

App::DocumentObjectExecReturn* DrawViewPart::execute(void)
{
    //    Base::Console().Message("DVP::execute() - %s\n", getNameInDocument());
    if (!keepUpdated()) {
        return DrawView::execute();
    }
    Part::TopoShape sourceShape = getSourceShape();
    if (sourceShape.isNull()) {
        // nothing to draw is the view's error, not a console line and an
        // empty view (docs/TechDrawErrors.md 3.2)
        return nothingToDraw(Source.getValues().empty() && XSource.getValues().empty());
    }
    //make sure the XDirection property is valid. Mostly for older models.
    if (!checkXDirection()) {
        Base::Vector3d newX = getXDirection();
        XDirection.setValue(newX);
        XDirection.purgeTouched();//don't trigger updates!
    }

    partExec(sourceShape);

    return DrawView::execute();
}

short DrawViewPart::mustExecute() const
{
    if (isRestoring()) {
        return TechDraw::DrawView::mustExecute();
    }

    if (Direction.isTouched() || Source.isTouched() || XSource.isTouched()
        || Perspective.isTouched() || Focus.isTouched() || Rotation.isTouched()
        || SmoothVisible.isTouched() || SeamVisible.isTouched() || IsoVisible.isTouched()
        || HardHidden.isTouched() || SmoothHidden.isTouched() || SeamHidden.isTouched()
        || IsoHidden.isTouched() || IsoCount.isTouched() || CoarseView.isTouched()
        || UseWireJoiner.isTouched()
        || CosmeticVertexes.isTouched() || CosmeticEdges.isTouched() || CenterLines.isTouched()) {
        return 1;
    }

    return TechDraw::DrawView::mustExecute();
}

void DrawViewPart::Restore(Base::XMLReader& reader)
{
    wireJoinerRestored = false;
    DrawView::Restore(reader);
    // A view of a file written before the property finds its faces as it
    // did (docs/HandsOnQueue.md entry 148): their numbers are what the file's
    // hatches and dimensions refer to
    if (!wireJoinerRestored) {
        UseWireJoiner.setValue(false);
        UseWireJoiner.purgeTouched();
    }
}

void DrawViewPart::onChanged(const App::Property* prop)
{
    if (prop == &UseWireJoiner && isRestoring()) {
        wireJoinerRestored = true;
    }
    if (prop == &ProjectedGeometry && !isRestoring()) {
        // an undo or a redo putting back the projection of the state it
        // leaves: drawn once the transaction is done (onUndoRedoFinished)
        auto doc = getDocument();
        if (doc && doc->isPerformingTransaction()) {
            m_undoneProjection = true;
            setStatus(App::PendingTransactionUpdate, true);
        }
    }
    if ((prop == &CosmeticEdges || prop == &CenterLines || prop == &CosmeticVertexes)
        && !isRestoring()) {
        // An undo or a redo putting back cosmetic records the drawing does not
        // hold: Extend and Shorten Line, among others, take a cosmetic line
        // out and add a new one, with a new id, and redraw from the records
        // they leave; the undo put the old record back and nothing drew it --
        // the view went on drawing the new line, a recompute too (617).
        // Drawn from the records once the transaction is done.
        auto doc = getDocument();
        if (doc && doc->isPerformingTransaction()) {
            m_undoneEdges = m_undoneEdges || prop == &CosmeticEdges;
            m_undoneLines = m_undoneLines || prop == &CenterLines;
            m_undoneVertices = m_undoneVertices || prop == &CosmeticVertexes;
            setStatus(App::PendingTransactionUpdate, true);
        }
    }

    if (!m_drewSinceOpen && !m_geometryFromStore && !isRestoring() && prop
        && changesTheDrawing(*prop)) {
        // Nothing stored and nothing drawn yet, and now another drawing than
        // the file's: its numbers have nothing to be checked against either
        // (register 971)
        m_emptyAtOpen = true;
    }

    // If the user has set PropertyVector Direction to zero, set it along the default value instead (Front View).
    // Otherwise bad things will happen because there'll be a normalization for direction calculations later.
    Base::Vector3d dir = Direction.getValue();
    if (DrawUtil::fpCompare(dir.Length(), 0.0)) {
        Direction.setValue(Base::Vector3d(0.0, -1.0, 0.0));
    }

    DrawView::onChanged(prop);
}

//! the shape handed to HLR by the last projection, element map and all
Part::TopoShape DrawViewPart::getProjectionShape() const
{
    if (!m_geometryObject) {
        return Part::TopoShape();
    }
    return m_geometryObject->getProjectionShape();
}

void DrawViewPart::partExec(const Part::TopoShape& shape)
{
    makeGeometryForShape(shape);
}

//! prepare the shape for HLR processing by centering, scaling and rotating it
void DrawViewPart::makeGeometryForShape(const Part::TopoShape& shape)
{
//    Base::Console().Message("DVP::makeGeometryForShape() - %s\n", getNameInDocument());

    // the source shape must not be transformed in place, so the pipeline works
    // on a copy.  makECopy is BRepBuilderAPI_Copy plus the element map.
    Part::TopoShape localShape = shape.makECopy();

    gp_Pnt gCentroid = ShapeUtils::findCentroid(localShape.getShape(), getProjectionCS());
    m_saveCentroid = DU::toVector3d(gCentroid);
    m_saveShape = centerScaleRotate(this, localShape, m_saveCentroid);

    buildGeometryObject(localShape, getProjectionCS());
}

//! Modify a shape by centering, scaling and rotating and return the centered (but not rotated) shape
Part::TopoShape DrawViewPart::centerScaleRotate(DrawViewPart* dvp, Part::TopoShape& inOutShape,
                                                Base::Vector3d centroid)
{
//    Base::Console().Message("DVP::centerScaleRotate() - %s\n", dvp->getNameInDocument());
    gp_Ax2 viewAxis = dvp->getProjectionCS();

    //center shape on origin
    Part::TopoShape centeredShape = ShapeUtils::moveShape(inOutShape, centroid * -1.0);

    inOutShape = ShapeUtils::scaleShape(centeredShape, dvp->getScale());
    if (!DrawUtil::fpCompare(dvp->Rotation.getValue(), 0.0)) {
        inOutShape = ShapeUtils::rotateShape(inOutShape, viewAxis,
                                           dvp->Rotation.getValue());//conventional rotation
    }
    //    BRepTools::Write(inOutShape.getShape(), "DVPScaled.brep");            //debug
    return centeredShape;
}

namespace
{
std::atomic<long> projectionsBegun {0};
std::atomic<long> supersededRan {0};
std::atomic<long> supersededDropped {0};

//! A making's work, on a pool thread. A later making of the view
//! superseded it (abortMakeGeometry: the cancel flag set, the watcher
//! dropped) while it waited in the pool: nothing it made would be drawn,
//! so it is not begun. One already running still runs to its end -- the
//! hidden line projection has no point to stop at -- and is counted
//! (docs/TechDrawStoredGeometry.md sec 12)
bool supersededBeforeItBegan(const Base::SequencerLauncher& progress)
{
    if (!progress.wasCanceled()) {
        return false;
    }
    ++supersededDropped;
    return true;
}

void noteEnd(const Base::SequencerLauncher& progress)
{
    if (progress.wasCanceled()) {
        ++supersededRan;
    }
}
}  // namespace

DrawViewPart::MakingCounts DrawViewPart::makingCounts()
{
    MakingCounts counts;
    counts.projections = projectionsBegun;
    counts.supersededRan = supersededRan;
    counts.supersededDropped = supersededDropped;
    return counts;
}

void DrawViewPart::resetMakingCounts()
{
    projectionsBegun = 0;
    supersededRan = 0;
    supersededDropped = 0;
}

//! create a geometry object and trigger the HLR process in another thread
void DrawViewPart::buildGeometryObject(const Part::TopoShape& shape, const gp_Ax2& viewAxis)
{
    abortMakeGeometry();
    ++m_makingsBegun;
    ++projectionsBegun;

    TechDraw::GeometryObjectPtr go(
        std::make_shared<TechDraw::GeometryObject>(getNameInDocument(), this));
    go->setIsoCount(IsoCount.getValue());
    go->isPerspective(Perspective.getValue());
    go->setFocus(Focus.getValue());
    go->usePolygonHLR(CoarseView.getValue());
    go->setScrubCount(ScrubCount.getValue());
    // Here, not on the worker: no preference is read there (ParameterWorkerScope)
    go->allowCrazyEdges(DrawUtil::crazyEdgesAllowed());

    if (CoarseView.getValue()) {
        //the polygon approximation HLR process runs quickly, so doesn't need to be in a
        //separate thread
        go->projectShapeWithPolygonAlgo(shape, viewAxis);
        onHlrFinished(go);
    }
    else if (!QCoreApplication::instance()) {
        // Headless, with no Qt application: no event loop would deliver a
        // worker's end, and the view would never be drawn -- projected here
        try {
            go->projectShape(shape, viewAxis);
        }
        catch (Standard_Failure& e) {
            FC_THROWM(Base::CADKernelError, "The hidden line projection failed: "
                          << (e.GetMessageString() ? e.GetMessageString()
                                                   : "an OpenCASCADE failure with no message"));
        }
        onHlrFinished(go);
    }
    else {
        // what the worker says when it fails: the view's recompute error,
        // given once it is back on this thread (docs/TechDrawErrors.md 3.1)
        auto failure = std::make_shared<std::string>();
        auto finished = [=] {
                if (m_progress && !m_progress->wasCanceled()) {
                    onHlrFinished(go);
                    return;
                }
                abortMakeGeometry();
                if (!failure->empty()) {
                    reportLateError(QCoreApplication::translate(
                        "TechDraw", "The hidden line projection failed: %1")
                        .arg(QString::fromStdString(*failure)).toStdString());
                }
                else {
                    makingCancelled();
                }
            };

        std::string message(Label.getValue());
        message += QT_TRANSLATE_NOOP("TechDraw", " finding hidden lines...");
        std::shared_ptr<Base::SequencerLauncher> progress = makingProgress(message);
        m_progress = progress;
        std::string featureName = getFullName();

        auto work = [=] {
                if (App::isShuttingDown()) {
                    // queued behind others when the application went: no
                    // one is left to draw it
                    progress->setCanceled(true);
                    return;
                }
                if (supersededBeforeItBegan(*progress)) {
                    return;
                }
                try {
                    progress->start(100);
                    go->projectShape(shape, viewAxis);
                    noteEnd(*progress);
                    return;
                } catch (Base::Exception &e) {
                    e.ReportException();
                    Base::Console().Error("DVP %s - HLR projection failed - %s **\n",
                                        featureName.c_str(), e.what());
                    *failure = e.what();
                } catch (Standard_Failure &e) {
                    Base::Console().Error("DVP %s - HLR projection failed - %s **\n",
                                        featureName.c_str(), e.GetMessageString());
                    *failure = e.GetMessageString() ? e.GetMessageString() : "";
                    if (failure->empty()) {
                        *failure = "an OpenCASCADE failure with no message";
                    }
                }
                // Only marked here: abortMakeGeometry() resets the watcher,
                // which on this thread destroyed the watcher waiting for it,
                // and its finished() -- where the failure is reported and the
                // rest is let go of, on the GUI thread -- never came
                progress->setCanceled(true);
            };
        waitingForHlr(true);
        startMaking(*this, m_hlrWatcher, work, finished);
    }
}

//! continue processing after hlr thread completes
void DrawViewPart::onHlrFinished(GeometryObjectPtr geometryObject)
{
    // the table drawn until now, and the centre it was made under: what
    // this making is measured against (wasRenumbered())
    const GeometryObjectPtr before = m_geometryObject;
    const Base::Vector3d centreBefore = m_tableCentre;
    m_geometryObject = geometryObject;
    m_drawingOfAnother = false;
    m_tableCentre = m_saveCentroid;

    //the projection ran in a worker and could only record indices; turning
    //them into element names reads the map, so it happens here, on the main
    //thread (docs/TopoNamingEnhance.md sec 8.2)
    m_geometryObject->nameEdgeGeometry();
    m_geometryObject->nameVertexGeometry();

    measureRenumbering(before, centreBefore);

    //the last hlr related task is to make a bbox of the results
    bbox = geometryObject->calcBoundingBox();

    waitingForHlr(false);
    m_progress.reset();
    postHlrTasks();//application level tasks that depend on HLR/GO being complete

    //start face finding in a separate thread.  We don't find faces when using the polygon
    //HLR method.
    if (handleFaces() && !CoarseView.getValue()) {
        std::string message(Label.getValue());
        message += QT_TRANSLATE_NOOP("TechDraw", " extracting faces...");
        std::shared_ptr<Base::SequencerLauncher> progress = makingProgress(message);
        m_progress = progress;

        auto faces = std::shared_ptr<std::vector<FacePtr>>(new std::vector<FacePtr>());
        // faces failed: the edges are drawn, so a warning, not an error
        // (docs/TechDrawErrors.md 3 b)
        auto failure = std::make_shared<std::string>();
        auto finished = [=] {
                if (m_progress && !m_progress->wasCanceled()) {
                    onFacesFinished(faces);
                    return;
                }
                abortMakeGeometry();
                if (!failure->empty()) {
                    reportLateWarning(QCoreApplication::translate(
                        "TechDraw", "No faces were found, so hatches and face references "
                                    "do not work in this view: %1")
                        .arg(QString::fromStdString(*failure)).toStdString());
                }
                else if (!App::isShuttingDown() && isAttachedToDocument()) {
                    // cancelled: the new edges are drawn, without the faces
                    // (563)
                    cancelledMaking(this,
                                    QCoreApplication::translate(
                                        "TechDraw",
                                        "Finding the faces of this view was cancelled: hatches "
                                        "and face references do not work in it. Recompute to "
                                        "update it.")
                                        .toStdString());
                }
                facesEndedWithout();
            };

        ExtractFaceParams params;
        params.featureName = getFullName();
        params.progress = progress;
        params.goEdges = geometryObject->getVisibleFaceEdges(
                SmoothVisible.getValue(), SeamVisible.getValue());
        params.faces = faces;
        params.wireJoiner = UseWireJoiner.getValue();
        params.newFaceFinder = newFaceFinder();
        params.allowCrazyEdges = DrawUtil::crazyEdgesAllowed();

        auto work = [=]{
                if (App::isShuttingDown()) {
                    params.progress->setCanceled(true);
                    return;
                }
                if (supersededBeforeItBegan(*params.progress)) {
                    return;
                }
                try {
                    extractFaces(params);
                    noteEnd(*params.progress);
                    return;
                } catch (Base::Exception &e) {
                    e.ReportException();
                    Base::Console().Error("DVP::partExec - %s - extractFaces failed - %s **\n",
                                        params.featureName.c_str(), e.what());
                    *failure = e.what();
                } catch (Standard_Failure& e) {
                    Base::Console().Error("DVP::partExec - %s - extractFaces failed - %s **\n",
                                        params.featureName.c_str(), e.GetMessageString());
                    *failure = e.GetMessageString() ? e.GetMessageString() : "";
                    if (failure->empty()) {
                        *failure = "an OpenCASCADE failure with no message";
                    }
                }
                params.progress->setCanceled(true);
            };
        waitingForFaces(true);
        startMaking(*this, m_faceWatcher, work, finished);
    }
    else {
        //no faces are coming, so the geometry is complete here
        captureGeometry();
        noteMade();
    }
}

//! the view complete: made in threads, all it took counts where the next
//! edit's recompute decides to go to a worker (docs/WorkerProcess.md sec 39);
//! made inline, the recompute's own time is all of it
void DrawViewPart::noteMade()
{
    if (!makesInline()) {
        App::WorkerRecompute::noteSeconds(
            *this, std::chrono::duration<double>(std::chrono::steady_clock::now() - m_madeSince)
                       .count());
    }
}

//! keep what the projection produced, so that reopening the document draws
//! this view without running the projection again
void DrawViewPart::captureGeometry()
{
    // the end of this view's recompute, run on in its threads: derived, as
    // what execute() writes is (docs/TechDrawStoredGeometry.md sec 6.2)
    App::TransactionDerived derived(this);
    if (!m_geometryObject || !Preferences::storeProjectedGeometry()) {
        ProjectedGeometry.clear();
        return;
    }
    ProjectedGeometry.capture(*m_geometryObject, m_saveCentroid);
}

//! A stored projection's cosmetics -- vertices, edges, centre lines -- each
//! name their record by its id. One that names no record of its kind, or a
//! record the projection does not hold, and that kind's cosmetics are taken
//! out of the installed geometry and added again from the records, as a
//! making adds them; the projection itself is not made again. A file of a
//! build before 371 gave its records new tags at every open while its
//! stored projection kept the tags of the session that made it, and the
//! records of one view could share a tag (each class seeded its random tags
//! by the second): its cosmetics were drawn with no format, and could not be
//! found by selection
void DrawViewPart::refreshStoredCosmetics()
{
    if (!m_geometryObject) {
        return;
    }
    std::multiset<std::string> edges;
    std::multiset<std::string> lines;
    std::multiset<std::string> vertices;
    for (auto& geom : m_geometryObject->getEdgeGeometry()) {
        if (geom->source() == SourceType::COSEDGE) {
            edges.insert(geom->getCosmeticTag());
        }
        else if (geom->source() == SourceType::CENTERLINE) {
            lines.insert(geom->getCosmeticTag());
        }
    }
    for (auto& v : m_geometryObject->getVertexGeometry()) {
        if (!v->getCosmeticTag().empty()) {
            vertices.insert(v->getCosmeticTag());
        }
    }
    auto same = [](const std::multiset<std::string>& stored, const std::vector<std::string>& held) {
        return stored == std::multiset<std::string>(held.begin(), held.end());
    };
    std::vector<std::string> held;
    for (auto ce : CosmeticEdges.getValues()) {
        held.push_back(ce->getTagAsString());
    }
    if (!same(edges, held)) {
        refreshCEGeoms();
    }
    held.clear();
    for (auto cl : CenterLines.getValues()) {
        held.push_back(cl->getTagAsString());
    }
    if (!same(lines, held)) {
        refreshCLGeoms();
    }
    held.clear();
    for (auto cv : CosmeticVertexes.getValues()) {
        held.push_back(cv->getTagAsString());
    }
    if (!same(vertices, held)) {
        refreshCVGeoms();
    }
}

//! put a stored projection back where a projection would have left it
bool DrawViewPart::restoreStoredGeometry()
{
    if (ProjectedGeometry.isEmpty()) {
        return false;
    }

    TechDraw::GeometryObjectPtr go(
        std::make_shared<TechDraw::GeometryObject>(getNameInDocument(), this));
    go->setIsoCount(IsoCount.getValue());
    go->isPerspective(Perspective.getValue());
    go->setFocus(Focus.getValue());
    go->usePolygonHLR(CoarseView.getValue());
    go->setScrubCount(ScrubCount.getValue());
    if (!ProjectedGeometry.restoreInto(*go)) {
        return false;
    }

    m_geometryObject = go;
    m_drawingOfAnother = false;
    m_saveCentroid = ProjectedGeometry.getCentroid();
    m_tableCentre = m_saveCentroid;
    // a drawing put back, with the references that belong to it: nothing
    // in it was renumbered (wasRenumbered())
    m_renumbered.clear();
    m_keysNow.clear();
    m_hasFacesBefore = false;
    m_measured.clear();
    // its cosmetics as the records are now: a projection stored by an older
    // build names them by tags that may match nothing here (371)
    refreshStoredCosmetics();
    bbox = m_geometryObject->calcBoundingBox();
    Base::Console().Log("DVP - %s reused a stored projection: %d edges, %d vertices, %d faces\n",
                        getNameInDocument(), ProjectedGeometry.countEdges(),
                        ProjectedGeometry.countVertices(), ProjectedGeometry.countFaces());
    return true;
}

//! whether the stored projection is still the projection this view would make
//! -- or, while the document is read back from its transaction log (a branch
//! switch, a version read whole), the projection the log supplies: the
//! version's own, with the view touched as it was saved, so the next
//! recompute projects it as it would have (docs/TransactionLogJournal.md sec 27.71)
bool DrawViewPart::canReuseStoredGeometry() const
{
    if (!m_geometryFromStore) {
        return false;
    }
    auto doc = getDocument();
    return (!m_restoredOutOfDate && !isTouched()) || (doc && doc->isReplaying());
}

bool DrawViewPart::leftToTheJob() const
{
    auto doc = getDocument();
    if (!m_restoredOutOfDate || m_restoredWaiting || !makesInline() || !doc
        || !doc->testStatus(App::Document::VersionDoc)) {
        return false;
    }
    for (auto d : getDimensions()) {
        if (d->needsDrawingOfFile()) {
            return false;
        }
    }
    return true;
}

//! The projection was cancelled -- its progress bar, the application
//! going: what waited for it (waitsForInputs()) is made with what is drawn,
//! as after a making that kept the last drawing (register 297)
void DrawViewPart::makingCancelled()
{
    if (App::isShuttingDown() || !isAttachedToDocument()) {
        return;
    }
    makingSucceeded();
    for (auto& b : getBalloons()) {
        makeAtMakingsEnd(b);
    }
    for (auto& d : getDimensions()) {
        makeAtMakingsEnd(d);
    }
    // Cancelled -- the user's Esc while it ran -- the view keeps what it drew
    // before, and shows it again: its drawing was taken away when this
    // making began, and nothing put it back, so the view stayed blank until
    // it was made again (563). It says so, and is marked for the next
    // recompute to make it again (cancelledMaking()).
    cancelledMaking(this,
                    QCoreApplication::translate(
                        "TechDraw",
                        "The update of this view was cancelled: it shows its drawing from "
                        "before. Recompute to update it.")
                        .toStdString());
    bumpGeometryRevision();
}

//! The faces were not found, failed or cancelled: the edges are drawn, so
//! the making is done, and the dimensions, which waited for the faces
//! (waitsForInputs()), are made with the edges (register 297)
void DrawViewPart::facesEndedWithout()
{
    if (App::isShuttingDown() || !isAttachedToDocument()) {
        return;
    }
    makingSucceeded();
    for (auto& d : getDimensions()) {
        makeAtMakingsEnd(d);
    }
    // a making's end: drawn by the view's own reaction (312)
    bumpGeometryRevision();
}

std::vector<App::DocumentObject*> DrawViewPart::madeAtItsEnd() const
{
    std::vector<App::DocumentObject*> made;
    for (auto d : getDimensions()) {
        made.push_back(d);
    }
    for (auto b : getBalloons()) {
        made.push_back(b);
    }
    return made;
}

void DrawViewPart::abortMaking()
{
    abortMakeGeometry();
    // another making, or none: not this one's to answer for
    makingSucceeded();
}

//! whether what a thread has made for this view is taken: not in no document,
//! deleted since or its making undone. Brought back it has not the drawing of
//! the state it is in: the undo leaves it to a recompute (resultInProperties)
bool DrawViewPart::takesMaking()
{
    if (isAttachedToDocument()) {
        return true;
    }
    abortMaking();
    m_makingDropped = true;
    return false;
}

bool DrawViewPart::resultInProperties() const
{
    // while a projection runs, what is drawn and stored may be older than the
    // state it is made from; it stays so where one was dropped
    return Preferences::storeProjectedGeometry() && !waitingForResult() && !m_makingDropped;
}

//! An undo or a redo put back the projection of the state it leaves, in
//! ProjectedGeometry: draw that one, not the projection still installed, which
//! is of the state it left (docs/TechDrawStoredGeometry.md sec 6).  A
//! projection still running is of that state too, and is dropped -- also when
//! the undo wrote only what it projects, the projection never having been
//! stored (resultInProperties; the view is then left to recompute).
void DrawViewPart::onUndoRedoFinished()
{
    const bool projection = m_undoneProjection;
    const bool edges = m_undoneEdges;
    const bool lines = m_undoneLines;
    const bool vertices = m_undoneVertices;
    m_undoneProjection = m_undoneEdges = m_undoneLines = m_undoneVertices = false;
    if (projection && ProjectedGeometry.isNothingDrawn()) {
        // the state had no drawing, and why is the next recompute's to say:
        // the failed view was left touched
        installNothing();
        touch();
    }
    else if (projection || !(edges || lines || vertices)) {
        // the stored projection put back brings its cosmetics in line with
        // the records (refreshStoredCosmetics)
        if (!installStored()) {
            // nothing stored to put back: only a recompute can make it again.
            // Until then what is drawn is of the state left, and should the
            // making fail it is not what this view drew before (makingFailed)
            m_drawingOfAnother = true;
            touch();
        }
    }
    else if (m_geometryObject) {
        // only records put back: the projection drawn is the state's; its
        // cosmetics are made again from the records (617)
        if (vertices) {
            refreshCVGeoms();
        }
        if (edges) {
            refreshCEGeoms();
        }
        if (lines) {
            refreshCLGeoms();
        }
        requestPaint();
    }
    if (isAttachedToDocument()) {
        // touched by the undo, as resultInProperties() asked
        m_makingDropped = false;
    }
    DrawView::onUndoRedoFinished();
}

//! what is running here is of another state: dropped, and the stored
//! projection drawn
bool DrawViewPart::installStored()
{
    abortMaking();
    if (!restoreStoredGeometry()) {
        return false;
    }
    // the formats on the edges of the drawing put back
    syncGeomFormatNames();
    // drawn, with what is drawn on it, by the view's own reaction
    bumpGeometryRevision();
    return true;
}

void DrawViewPart::installNothing()
{
    abortMaking();
    dropDrawing();
    bumpGeometryRevision();
}

void DrawViewPart::dropDrawing()
{
    m_drawingOfAnother = false;
    m_geometryObject.reset();
    m_saveCentroid = Base::Vector3d();
    m_tableCentre = m_saveCentroid;
    m_renumbered.clear();
    m_keysNow.clear();
    m_hasFacesBefore = false;
    m_measured.clear();
    bbox = Base::BoundBox3d();
}

//! a projection installed or made here: whatever draws this view, its
//! dimensions and its balloons follows (ViewProviderViewPart::updateData).
//! A count of repaints, never saved: written as bookkeeping, it is in no
//! undo step, marks nothing modified, and is no change of the design to a
//! worker's job (WriteScope.h)
void DrawViewPart::bumpGeometryRevision()
{
    App::WriteScope bookkeeping(App::WriteCause::Bookkeeping);
    GeometryRevision.setValue(GeometryRevision.getValue() + 1);
}

//! A worker made this view -- inline, a console process (makesInline) --
//! and its values were put in in place of execute(): the projection is in
//! ProjectedGeometry, a section's cut and a detail's piece beside it, and is
//! installed as after an undo (docs/WorkerProcess.md sec 39). Called once
//! the entry is in (PropertyProjectedGeometry::afterRestore), before the
//! view's dimensions are asked, so they measure this projection
void DrawViewPart::installPutIn()
{
    // made elsewhere, but a making all the same: measured against what was
    // drawn here (wasRenumbered())
    const GeometryObjectPtr before = m_geometryObject;
    const Base::Vector3d centreBefore = m_tableCentre;
    if (installStored()) {
        measureRenumbering(before, centreBefore);
    }
    else {
        Base::Console().Warning("%s: the projection a worker made did not read back\n",
                                Label.getValue());
    }
}

//! the recompute's start, for the time it takes (noteMade()). A worker's
//! result put in for it is installed as it arrives (installPutIn())
App::DocumentObjectExecReturn* DrawViewPart::recompute()
{
    m_madeSince = std::chrono::steady_clock::now();
    App::DocumentObjectExecReturn* ret = DrawView::recompute();
    return ret;
}

bool DrawViewPart::changesTheDrawing(const App::Property& prop) const
{
    return &prop == &Direction || &prop == &Rotation || &prop == &Source || &prop == &XSource;
}

std::vector<App::DocumentObject*> DrawViewPart::drawingInputs() const
{
    return getAllSources();
}

namespace
{
//! The views opened with nothing stored, by document: asked once to keep
//! what they would be drawn of, before the first shape changes anywhere
//! since -- a recompute of one feature (a task panel's), another document's
//! recompute, a shape a script sets -- or the first recompute of a document,
//! for a source whose shape is no property of its own (a link)
std::mutex theUndrawnMutex;
std::map<const App::Document*, std::vector<long>> theUndrawn;
//! the documents in theUndrawn: read at every property change
std::atomic<int> theUndrawnDocs {0};

void keepInputsOfUndrawn()
{
    if (theUndrawnDocs.load(std::memory_order_relaxed) == 0) {
        return;
    }
    std::map<const App::Document*, std::vector<long>> noted;
    {
        std::lock_guard<std::mutex> lock(theUndrawnMutex);
        for (auto it = theUndrawn.begin(); it != theUndrawn.end();) {
            if (it->first->testStatus(App::Document::Restoring)) {
                // still being read: its sources are not all there yet
                ++it;
                continue;
            }
            noted.insert(*it);
            it = theUndrawn.erase(it);
        }
        theUndrawnDocs.store(int(theUndrawn.size()), std::memory_order_relaxed);
    }
    for (const auto& entry : noted) {
        for (long id : entry.second) {
            if (auto view = dynamic_cast<DrawViewPart*>(entry.first->getObjectByID(id))) {
                view->keepInputsOfOpen();
            }
        }
    }
}

//! before the first recompute of `doc` since it was opened, or since a shape
//! was changed: DrawViewPart::drawBeforeRecompute()
void drawUndrawn(const App::Document& doc)
{
    if (theUndrawnDocs.load(std::memory_order_relaxed) == 0
        || doc.testStatus(App::Document::Restoring)) {
        return;
    }
    std::vector<long> ids;
    {
        std::lock_guard<std::mutex> lock(theUndrawnMutex);
        auto it = theUndrawn.find(&doc);
        if (it == theUndrawn.end()) {
            return;
        }
        ids = it->second;
    }
    for (long id : ids) {
        if (auto view = dynamic_cast<DrawViewPart*>(doc.getObjectByID(id))) {
            view->drawBeforeRecompute();
        }
    }
}

void keepInputsBeforeShape(const App::DocumentObject& obj, const App::Property& prop)
{
    if (theUndrawnDocs.load(std::memory_order_relaxed) == 0) {
        return;
    }
    if (!prop.isDerivedFrom(Part::PropertyPartShape::getClassTypeId())) {
        return;
    }
    // the file's own shape, read when it is first asked for: no change, and
    // the views are still to be drawn from it (register 1337)
    if (obj.isRestoring()) {
        return;
    }
    auto doc = obj.getDocument();
    if (!doc || doc->testStatus(App::Document::Restoring)) {
        return;
    }
    keepInputsOfUndrawn();
}

void forgetUndrawn(const App::Document& doc)
{
    if (theUndrawnDocs.load(std::memory_order_relaxed) == 0) {
        return;
    }
    // closed with nothing recomputed: its ids are not those of a document
    // made later at the same address
    std::lock_guard<std::mutex> lock(theUndrawnMutex);
    theUndrawn.erase(&doc);
    theUndrawnDocs.store(int(theUndrawn.size()), std::memory_order_relaxed);
}

void noteUndrawn(const App::Document* doc, long id)
{
    static std::once_flag connected;
    std::call_once(connected, []() {
        App::GetApplication().signalBeforeChangeObject.connect(&keepInputsBeforeShape);
        App::GetApplication().signalBeforeRecomputeDocument.connect(
            [](const App::Document& doc) {
                drawUndrawn(doc);
                keepInputsOfUndrawn();
            });
        App::GetApplication().signalDeleteDocument.connect(&forgetUndrawn);
    });
    std::lock_guard<std::mutex> lock(theUndrawnMutex);
    theUndrawn[doc].push_back(id);
    theUndrawnDocs.store(int(theUndrawn.size()), std::memory_order_relaxed);
}

//! The same shape, made again or not: in order, each vertex's point and each
//! edge's middle where the other's is
bool sameInOrder(const TopoDS_Shape& a, const TopoDS_Shape& b)
{
    if (a.IsNull() || b.IsNull()) {
        return a.IsNull() == b.IsNull();
    }
    if (a.IsPartner(b) && a.Location() == b.Location()) {
        return true;
    }
    const double tolerance = 1e-6;
    TopTools_IndexedMapOfShape va, vb, ea, eb;
    TopExp::MapShapes(a, TopAbs_VERTEX, va);
    TopExp::MapShapes(b, TopAbs_VERTEX, vb);
    TopExp::MapShapes(a, TopAbs_EDGE, ea);
    TopExp::MapShapes(b, TopAbs_EDGE, eb);
    if (va.Extent() != vb.Extent() || ea.Extent() != eb.Extent()) {
        return false;
    }
    for (int i = 1; i <= va.Extent(); ++i) {
        if (BRep_Tool::Pnt(TopoDS::Vertex(va(i)))
                .Distance(BRep_Tool::Pnt(TopoDS::Vertex(vb(i)))) > tolerance) {
            return false;
        }
    }
    auto middle = [](const TopoDS_Shape& edge, gp_Pnt& at) {
        try {
            BRepAdaptor_Curve curve(TopoDS::Edge(edge));
            at = curve.Value(0.5 * (curve.FirstParameter() + curve.LastParameter()));
            return true;
        }
        catch (const Standard_Failure&) {
            return false;   // a degenerate edge: its vertices said it
        }
    };
    for (int i = 1; i <= ea.Extent(); ++i) {
        gp_Pnt pa, pb;
        const bool hasA = middle(ea(i), pa);
        const bool hasB = middle(eb(i), pb);
        if (hasA != hasB || (hasA && pa.Distance(pb) > tolerance)) {
            return false;
        }
    }
    return true;
}

std::vector<TopoDS_Shape> shapesOf(const std::vector<App::DocumentObject*>& inputs)
{
    std::vector<TopoDS_Shape> shapes;
    shapes.reserve(inputs.size());
    for (auto obj : inputs) {
        TopoDS_Shape shape;
        try {
            if (obj && obj->getNameInDocument()) {
                shape = Part::Feature::getShape(obj);
            }
        }
        catch (const Base::Exception&) {
        }
        catch (const Standard_Failure&) {
        }
        shapes.push_back(shape);
    }
    return shapes;
}
}  // namespace

void DrawViewPart::drawBeforeRecompute()
{
    if (!waitingForResult()) {
        return;
    }
    std::vector<DrawViewDimension*> due;
    for (auto dim : getDimensions()) {
        if (dim->needsDrawingOfFile()) {
            due.push_back(dim);
        }
    }
    if (due.empty()) {
        return;
    }
    if (hasGeometry()) {
        // its edges are drawn and its faces are being found: the dimensions
        // wait for those, and the recompute was to make the view again before
        // they had come. Measured now, to the edges; one of a face only by
        // the view made whole
        auto ofFace = [](const DrawViewDimension* dim) {
            const std::vector<std::string> subs = dim->References2D.getSubValues();
            return std::any_of(subs.begin(), subs.end(), [](const std::string& sub) {
                return DrawUtil::getGeomTypeFromName(sub) == "Face";
            });
        };
        if (std::none_of(due.begin(), due.end(), ofFace)) {
            for (auto dim : due) {
                makeAtMakingsEnd(dim);
            }
            return;
        }
    }
    InlineScope scope;
    // a section or a detail of a section that is cutting still has nothing
    // to be made from: that one first
    const std::vector<App::DocumentObject*> from = getOutList();
    for (auto obj : from) {
        auto view = dynamic_cast<DrawViewPart*>(obj);
        if (view && view != this && !view->hasGeometry() && view->waitingForResult()) {
            view->recomputeFeature();
        }
    }
    recomputeFeature();
}

void DrawViewPart::keepInputsOfOpen()
{
    if (m_drewSinceOpen || m_geometryFromStore || m_inputsKept) {
        return;
    }
    m_inputsOfOpen = shapesOf(drawingInputs());
    m_inputsKept = true;
}

bool DrawViewPart::inputsChangedSinceOpen() const
{
    if (!m_inputsKept) {
        // no recompute since the file was opened: drawn of what the file has
        return false;
    }
    const std::vector<TopoDS_Shape> now = shapesOf(drawingInputs());
    if (now.size() != m_inputsOfOpen.size()) {
        return true;
    }
    for (std::size_t i = 0; i < now.size(); ++i) {
        if (!sameInOrder(m_inputsOfOpen[i], now[i])) {
            return true;
        }
    }
    return false;
}

void DrawViewPart::onDocumentRestored()
{
    // A view written while it was out of date has to project again whatever
    // it stored. Its touched flag cannot say so here: every property the
    // restore read touched it, and Document::afterRestore purges that only
    // after this call -- isTouched() was true for every view, and every open
    // projected every view again (docs/TechDrawStoredGeometry.md sec 10).
    // What the file says is the document's to answer. A view the restore
    // itself leaves touched (an expression, a link it had to fix) is still
    // touched when the page asks (canReuseStoredGeometry).
    auto doc = getDocument();
    m_restoredOutOfDate = doc ? doc->wasSavedTouched(this) : isTouched();
    m_restoredWaiting = doc && doc->wasSavedWaiting(this);
    m_drewSinceOpen = false;
    m_emptyAtOpen = false;
    m_drawingUnchecked = false;
    // each cosmetic record its id before the stored projection is matched
    // against them (371)
    assignIds();
    m_geometryFromStore = restoreStoredGeometry();
    // Its last making failed and left nothing to restore: the first drawing
    // from here on has nothing its numbers could be checked against. Only a
    // failure in this program said so, and one that had just opened the file
    // -- a worker always has -- took the edge at a dimension's number for its
    // own (register 971)
    m_emptyAtOpen = !m_geometryFromStore && (isError() || ProjectedGeometry.isFailed());
    m_inputsOfOpen.clear();
    m_inputsKept = false;
    if (!m_geometryFromStore && doc) {
        noteUndrawn(doc, getID());
    }
    if (m_geometryFromStore) {
        // the drawing as it was saved: where a format written before its
        // edge's geometry was kept records it (docs/TechDrawErrors.md 4)
        syncGeomFormatNames();
        bumpGeometryRevision();
    }

    DrawView::onDocumentRestored();
}

//! The making failed. With nothing drawn, a dimension on this view has
//! nothing to measure and says so itself (DrawViewDimension::execute) --
//! once it is asked: the document does not recompute what depends on a
//! failed object, and where the making ended after the view's recompute its
//! dimensions were done before, against a view still making, which is no
//! error. So they are asked here, once, as postHlrTasks() asks them when a
//! making succeeds. A view that keeps what it drew last leaves them as they
//! are: they still measure that. No loop: a dimension's recompute makes
//! nothing of its view (docs/TechDrawErrors.md 3.5).
void DrawViewPart::makingFailed()
{
    // the state is known as one whose making failed, for an undo or a redo to
    // it, and from it
    if (Preferences::storeProjectedGeometry()) {
        App::TransactionDerived derived(this);
        ProjectedGeometry.setFailed();
    }
    if (m_drawingOfAnother) {
        // an undo's or a redo's: the state it came to never drew this
        dropDrawing();
        bumpGeometryRevision();
    }
    if (hasGeometry()) {
        return;
    }
    // ended with nothing drawn: before any drawing since the open, the
    // formats' first drawing will be one they were not saved with
    noteDrawing(false);
    // not left to the recompute (leftToTheRecompute()): it does not make
    // what is above a failed view
    for (auto& d : getDimensions()) {
        Base::ObjectStatusLocker<App::ObjectStatus, App::DocumentObject> guard(
            App::ObjectStatus::NoTouch, d);
        d->enforceRecompute();
        d->recomputeFeature();
    }
}

//! run any tasks that need to been done after geometry is available
void DrawViewPart::postHlrTasks()
{
    if (!m_geometryObject)
        return;

    //    Base::Console().Message("DVP::postHlrTasks() - %s\n", getNameInDocument());
    //what the references say of the numbering, before any of them moves
    measureReferences(false);

    //an edge's number moves whenever the projection gains or loses one, so a
    //format override is carried by the edge's name and put back here, where
    //the projected edges first exist
    syncGeomFormatNames();

    //add geometry that doesn't come from HLR
    addCosmeticVertexesToGeom();
    addCosmeticEdgesToGeom();
    addReferencesToGeom();
    addPoints();

    //balloons need to be recomputed here because their
    //references will be invalid until the geometry exists
    std::vector<TechDraw::DrawViewBalloon*> bals = getBalloons();
    for (auto& b : bals) {
        makeAtMakingsEnd(b);
    }
    // Dimensions need to be recomputed now if face finding is not going to take place.
    if (!handleFaces() || CoarseView.getValue()) {
        // the making is done
        makingSucceeded();
        std::vector<TechDraw::DrawViewDimension*> dims = getDimensions();
        for (auto& d : dims) {
            makeAtMakingsEnd(d);
        }
    }

    //second pass if required
    if (ScaleType.isValue("Automatic") && !checkFit()) {
        double newScale = autoScale();
        Scale.setValue(newScale);
        Scale.purgeTouched();
        partExec(m_saveShape);
    }

    overrideKeepUpdated(false);

    bumpGeometryRevision();
}

App::DocumentObjectExecReturn* DrawViewPart::nothingToDraw(bool noSources)
{
    if (noSources) {
        return new App::DocumentObjectExecReturn(
            QCoreApplication::translate("TechDraw", "The view has no source objects to draw")
                .toStdString(),
            this);
    }
    return new App::DocumentObjectExecReturn(
        QCoreApplication::translate("TechDraw", "The view's source objects have no shape to draw")
            .toStdString(),
        this);
}

//! A hatch whose faces are gone from this view, said where it is seen: on the
//! hatch, in error, when none is left; on this view, a warning, when some
//! are (docs/TechDrawErrors.md 3.2). Its faces can only be checked once the
//! view's faces exist: here when they are found in the threads, after the
//! hatch's own recompute. A view made synchronously -- in a console process --
//! found them before it, and the hatch's execute says so itself
//! (DrawHatch::execute(), register 530).
QStringList DrawViewPart::lostHatchFaces(const std::vector<std::string>& subNames) const
{
    QStringList lost;
    const size_t faceCount = getFaceGeometry().size();
    if (faceCount == 0) {
        // no faces at all is the view's own warning
        return lost;
    }
    for (const auto& sub : subNames) {
        int index = -1;
        try {
            index = DrawUtil::getIndexFromName(sub);
        }
        catch (const Base::Exception&) {
        }
        if (index < 0 || static_cast<size_t>(index) >= faceCount) {
            lost << QString::fromStdString(sub);
        }
    }
    return lost;
}

std::string DrawViewPart::hatchFacesWhy(const std::vector<std::string>& subNames,
                                        const std::vector<std::string>& saved) const
{
    const QStringList lost = lostHatchFaces(subNames);
    if (lost.isEmpty() || lost.size() != static_cast<int>(subNames.size())) {
        return {};
    }
    // all of them lost here: one ever recorded was in the view once
    const bool wasThere = saved.size() == subNames.size()
        && std::any_of(saved.begin(), saved.end(),
                       [](const std::string& entry) { return !entry.empty(); });
    if (!wasThere) {
        return QCoreApplication::translate(
                   "TechDraw", "The faces it hatches (%1) are not in the view %2")
            .arg(lost.join(QStringLiteral(", ")), QString::fromUtf8(Label.getValue()))
            .toStdString();
    }
    return QCoreApplication::translate(
               "TechDraw", "The faces it hatches (%1) are no longer in the view %2")
        .arg(lost.join(QStringLiteral(", ")), QString::fromUtf8(Label.getValue()))
        .toStdString();
}

void DrawViewPart::checkHatchFaces(App::DocumentObject* hatch,
                                   const std::vector<std::string>& subNames,
                                   const std::vector<std::string>& saved)
{
    if (!hatch || subNames.empty()) {
        return;
    }
    const QStringList lost = lostHatchFaces(subNames);
    if (lost.isEmpty()) {
        return;
    }
    if (lost.size() == static_cast<int>(subNames.size())) {
        std::string why = hatchFacesWhy(subNames, saved);
        Base::Console().Error("%s: %s\n", hatch->Label.getValue(), why.c_str());
        getDocument()->setErrorDescription(hatch, why.c_str());
        getDocument()->signalRecomputedObject(*hatch);
        return;
    }
    reportLateWarning(QCoreApplication::translate(
        "TechDraw", "The hatch %1 has lost faces %2, which are no longer in this view")
        .arg(QString::fromUtf8(hatch->Label.getValue()), lost.join(QStringLiteral(", ")))
        .toStdString());
}

// Run any tasks that need to be done after faces are available
void DrawViewPart::postFaceExtractionTasks()
{
    // the making is done: its faces are found
    makingSucceeded();

    // Some centerlines depend on faces so we could not add CL geometry before now
    addCenterLinesToGeom();

    // A face is numbered by its area, so a hatch's reference into this view can
    // only be checked now that the faces exist -- and it is checked by name,
    // which the numbering does not disturb, with the face's geometry to
    // confirm it.  One found by its name alone is not moved: the hatch is in
    // error, saying so, until the user's edit settles it.
    auto nameMoved = [this](App::DocumentObject* hatch, const std::string& why) {
        if (why.empty()) {
            return false;
        }
        Base::Console().Error("%s: %s\n", hatch->Label.getValue(), why.c_str());
        getDocument()->setErrorDescription(hatch, why.c_str());
        getDocument()->signalRecomputedObject(*hatch);
        return true;
    };
    for (auto& hatch : getHatches()) {
        hatch->fixByName();
        hatch->updateSavedNames();
        if (!nameMoved(hatch, hatch->whyNameMoved())) {
            checkHatchFaces(hatch, hatch->Source.getSubValues(),
                            hatch->SavedNames.getValues());
        }
    }
    for (auto& hatch : getGeomHatches()) {
        hatch->fixByName();
        hatch->updateSavedNames();
        if (!nameMoved(hatch, hatch->whyNameMoved())) {
            checkHatchFaces(hatch, hatch->Source.getSubValues(),
                            hatch->SavedNames.getValues());
        }
        // trimmed to the faces now, once, not at each redraw
        hatch->makeTrimmedLines();
    }

    // Dimensions need to be recomputed because their references will be invalid
    //  until all the geometry (including centerlines dependent on faces) exists.
    std::vector<TechDraw::DrawViewDimension*> dims = getDimensions();
    for (auto& d : dims) {
        makeAtMakingsEnd(d);
    }

    bumpGeometryRevision();
}


//! make faces from the edge geometry
void DrawViewPart::extractFaces(const ExtractFaceParams &params)
{
    const std::vector<TechDraw::BaseGeomPtr>& goEdges = params.goEdges;

    params.progress->setTotalSteps(100);
    params.progress->start();

    if (goEdges.empty()) {
        //        Base::Console().Message("DVP::extractFaces - %s - no face edges available!\n", getNameInDocument());    //debug
        return;
    }

    if (params.wireJoiner) {
        findFacesJoined(params, goEdges);
    } else if (params.newFaceFinder) {
        findFacesNew(params, goEdges);
    } else {
        findFacesOld(params, goEdges);
    }
}

// use the revised face finder algo
void DrawViewPart::findFacesNew(const ExtractFaceParams &params,
                                const std::vector<BaseGeomPtr> &goEdges)
{
    std::vector<TopoDS_Edge> closedEdges;
    std::vector<TopoDS_Edge> cleanEdges = DrawProjectSplit::scrubEdges(goEdges, closedEdges);

    if (cleanEdges.empty() && closedEdges.empty()) {
        //how does this happen?  something wrong somewhere
        //            Base::Console().Message("DVP::extractFaces - no clean or closed wires\n");    //debug
        return;
    }

    //use EdgeWalker to make wires from edges
    EdgeWalker eWalker;
    std::vector<TopoDS_Wire> sortedWires;
    try {
        if (!cleanEdges.empty()) {
            sortedWires = eWalker.execute(cleanEdges, true);//include outer wire
        }
    }
    catch (Base::Exception& e) {
        THROWM(Base::RuntimeError, e.what())
    }
    params.progress->setProgress(5);

    std::vector<TopoDS_Wire> closedWires;
    for (auto& e : closedEdges) {
        BRepBuilderAPI_MakeWire mkWire(e);
        TopoDS_Wire w = mkWire.Wire();
        closedWires.push_back(w);
    }
    if (!closedWires.empty()) {
        sortedWires.insert(sortedWires.end(), closedWires.begin(), closedWires.end());
        //inserting the closedWires that did not go through EdgeWalker into
        //sortedWires ruins EdgeWalker's sort by size, so we have to do it again.
        sortedWires = eWalker.sortWiresBySize(sortedWires);
    }
    params.progress->setProgress(20);

    if (sortedWires.empty()) {
        Base::Console().Error(
            "DVP::extractFaces - %s - Can't make faces from projected edges\n",
            params.featureName.c_str());
    }
    else {
        constexpr double minWireArea = 0.000001;//arbitrary very small face size
        std::vector<TopoDS_Wire>::iterator itWire = sortedWires.begin();
        for (; itWire != sortedWires.end(); itWire++) {
            if (!BRep_Tool::IsClosed(*itWire)) {
                continue;//can not make a face from open wire
            }

            double area = ShapeAnalysis::ContourArea(*itWire);
            if (area <= minWireArea) {
                continue;//can not make a face from wire with no area
            }

            TechDraw::FacePtr f(std::make_shared<TechDraw::Face>());
            const TopoDS_Wire& wire = (*itWire);
            f->wires.push_back(new TechDraw::Wire(wire, params.allowCrazyEdges));
            params.faces->push_back(f);
        }
    }
}

// The faces found by Part's WireJoiner (docs/HandsOnQueue.md entry 148).
// The joiner takes the drawing's edges as they are and splits them where
// they cross and merges what overlaps itself, within TechDraw's tolerance;
// they are not run through OCCT's general fuse first, as for the other
// finders: the fuse's fuzzy result made the joiner close loops through one
// vertex more than once, regions apart joined into one face (the user
// 2026-12-11, Top003 of scanner.FCStd: "Face4 joins two upper screw hole,
// but the two holes also form their own face"). It then finds the
// smallest closed wires, and each is a face with the wires directly inside
// it as its holes -- and each of those a face of its own again, at any
// depth: on a drawing every closed region is a face, as a sketch's internal
// faces are (Part::FaceMakerRing). Keeping only every other depth, as a
// profile made into material does, left a pocket's outline and the holes
// beside it no face (the user 2026-12-11, Top003 of scanner.FCStd). The old
// finders made a face of every wire alone, a hole's too, and none had holes.
void DrawViewPart::findFacesJoined(const ExtractFaceParams &params,
                                   const std::vector<BaseGeomPtr> &goEdges)
{
    // copies: the loose tolerance of face finding stays off the drawing's
    // own edges (as DrawProjectSplit::scrubEdges copies them)
    std::vector<TopoDS_Shape> edges;
    for (const auto& geom : goEdges) {
        const TopoDS_Edge& edge = geom->getOCCEdge();
        if (edge.IsNull() || DrawUtil::isZeroEdge(edge, 2.0 * EWTOLERANCE)) {
            continue;
        }
        BRepBuilderAPI_Copy copier(edge, /*copyGeometry*/ true, /*copyMesh*/ false);
        edges.push_back(copier.Shape());
    }
    if (edges.empty()) {
        return;
    }
    params.progress->setProgress(5);

    Part::TopoShape wires;
    try {
        Part::WireJoiner joiner;
        joiner.setTightBound(true);
        joiner.setSplitEdges(true);
        joiner.setMergeEdges(true);
        // the fuse's fuzzy reach, which the other finders close gaps with
        joiner.setTolerance(FUZZYADJUST * EWTOLERANCE);
        joiner.addShape(edges);
        if (joiner.Shape().IsNull() || !joiner.getResultWires(wires)) {
            return;
        }
    }
    catch (Standard_Failure& e) {
        THROWM(Base::RuntimeError, e.GetMessageString())
    }
    params.progress->setProgress(20);

    constexpr double minWireArea = 0.000001;//arbitrary very small face size
    struct Loop {
        TopoDS_Wire wire;
        TopoDS_Face face;
        Bnd_Box box;
        gp_Pnt probe;
        double area = 0.0;
        int depth = 0;
        int parent = -1;
    };
    std::vector<Loop> loops;
    for (const auto& w : wires.getSubTopoShapes(TopAbs_WIRE)) {
        const TopoDS_Wire& wire = TopoDS::Wire(w.getShape());
        if (!BRep_Tool::IsClosed(wire)) {
            continue;
        }
        Loop loop;
        loop.area = std::fabs(ShapeAnalysis::ContourArea(wire));
        if (loop.area <= minWireArea) {
            continue;
        }
        // A sliver between two edges that all but coincide (the fuse merged
        // them before the joiner took the edges as they are): thinner on
        // average than the joiner's tolerance tells apart, no face
        GProp_GProps lengthProps;
        BRepGProp::LinearProperties(wire, lengthProps);
        if (2.0 * loop.area < 10.0 * EWTOLERANCE * lengthProps.Mass()) {
            continue;
        }
        BRepBuilderAPI_MakeFace mkFace(wire, true);
        TopExp_Explorer xp(wire, TopAbs_EDGE);
        if (!mkFace.IsDone() || !xp.More()) {
            continue;
        }
        loop.wire = wire;
        loop.face = mkFace.Face();
        BRepBndLib::Add(wire, loop.box);
        // a point of the wire: the middle of its first edge
        BRepAdaptor_Curve curve(TopoDS::Edge(xp.Current()));
        loop.probe = curve.Value((curve.FirstParameter() + curve.LastParameter()) / 2.0);
        loops.push_back(std::move(loop));
    }
    // biggest first: a wire's parent, the smallest wire around it, comes
    // before it
    std::stable_sort(loops.begin(), loops.end(),
                     [](const Loop& a, const Loop& b) { return a.area > b.area; });
    for (std::size_t i = 0; i < loops.size(); ++i) {
        for (std::size_t j = i; j-- > 0;) {
            if (loops[j].box.IsOut(loops[i].probe)) {
                continue;
            }
            BRepClass_FaceClassifier classifier(loops[j].face, loops[i].probe, EWTOLERANCE);
            if (classifier.State() == TopAbs_IN) {
                loops[i].parent = static_cast<int>(j);
                loops[i].depth = loops[j].depth + 1;
                break;
            }
        }
    }
    params.progress->setProgress(40);

    for (std::size_t i = 0; i < loops.size(); ++i) {
        TechDraw::FacePtr f(std::make_shared<TechDraw::Face>());
        f->wires.push_back(new TechDraw::Wire(loops[i].wire, params.allowCrazyEdges));
        for (const auto& hole : loops) {
            if (hole.parent == static_cast<int>(i)) {
                f->wires.push_back(new TechDraw::Wire(hole.wire, params.allowCrazyEdges));
            }
        }
        params.faces->push_back(f);
    }
}

// original face finding method
void DrawViewPart::findFacesOld(const ExtractFaceParams &params,
                                const std::vector<BaseGeomPtr> &goEdges)
{
    //make a copy of the input edges so the loose tolerances of face finding are
    //not applied to the real edge geometry.  See TopoDS_Shape::TShape().
    std::vector<TopoDS_Edge> copyEdges;
    bool copyGeometry = true;
    bool copyMesh = false;
    for (const auto& e : goEdges) {
        BRepBuilderAPI_Copy copier(e->getOCCEdge(), copyGeometry, copyMesh);
        copyEdges.push_back(TopoDS::Edge(copier.Shape()));
    }
    std::vector<TopoDS_Edge> nonZero;
    for (auto& e : copyEdges) {//drop any zero edges (shouldn't be any by now!!!)
        if (!DrawUtil::isZeroEdge(e)) {
            nonZero.push_back(e);
        }
    }

    int steps = params.progress->progress() + nonZero.size();
    params.progress->setTotalSteps(steps + 40);

    //HLR algo does not provide all edge intersections for edge endpoints.
    //need to split long edges touched by Vertex of another edge
    std::vector<splitPoint> splits;
    std::vector<TopoDS_Edge>::iterator itOuter = nonZero.begin();
    int iOuter = 0;
    for (; itOuter != nonZero.end(); ++itOuter, iOuter++) {//*** itOuter != nonZero.end() - 1
        params.progress->next(/*canAbort*/true);
        TopoDS_Vertex v1 = TopExp::FirstVertex((*itOuter));
        TopoDS_Vertex v2 = TopExp::LastVertex((*itOuter));
        Bnd_Box sOuter;
        BRepBndLib::AddOptimal(*itOuter, sOuter);
        sOuter.SetGap(0.1);
        if (sOuter.IsVoid()) {
            continue;
        }
        if (DrawUtil::isZeroEdge(*itOuter)) {
            continue;                   //skip zero length edges. shouldn't happen ;)
        }
        int iInner = 0;
        std::vector<TopoDS_Edge>::iterator itInner = nonZero.begin();//***sb itOuter + 1;
        for (; itInner != nonZero.end(); ++itInner, iInner++) {
            if (iInner == iOuter) {
                continue;
            }
            if (DrawUtil::isZeroEdge((*itInner))) {
                continue;//skip zero length edges. shouldn't happen ;)
            }

            Bnd_Box sInner;
            BRepBndLib::AddOptimal(*itInner, sInner);
            sInner.SetGap(0.1);
            if (sInner.IsVoid()) {
                continue;
            }
            if (sOuter.IsOut(sInner)) {//bboxes of edges don't intersect, don't bother
                continue;
            }

            double param = -1;
            if (DrawProjectSplit::isOnEdge((*itInner), v1, param, false)) {
                gp_Pnt pnt1 = BRep_Tool::Pnt(v1);
                splitPoint s1;
                s1.i = iInner;
                s1.v = Base::Vector3d(pnt1.X(), pnt1.Y(), pnt1.Z());
                s1.param = param;
                splits.push_back(s1);
            }
            if (DrawProjectSplit::isOnEdge((*itInner), v2, param, false)) {
                gp_Pnt pnt2 = BRep_Tool::Pnt(v2);
                splitPoint s2;
                s2.i = iInner;
                s2.v = Base::Vector3d(pnt2.X(), pnt2.Y(), pnt2.Z());
                s2.param = param;
                splits.push_back(s2);
            }
        }//inner loop
    }    //outer loop

    params.progress->setProgress(params.progress->progress() + 10);

    std::vector<splitPoint> sorted = DrawProjectSplit::sortSplits(splits, true);
    auto last = std::unique(sorted.begin(), sorted.end(),
                            DrawProjectSplit::splitEqual);//duplicates to back
    sorted.erase(last, sorted.end());                     //remove dupl splits
    std::vector<TopoDS_Edge> newEdges = DrawProjectSplit::splitEdges(nonZero, sorted);

    if (newEdges.empty()) {
        return;
    }

    params.progress->setProgress(params.progress->progress() + 10);

    newEdges = DrawProjectSplit::removeDuplicateEdges(newEdges);

    params.progress->setProgress(params.progress->progress() + 10);

    //find all the wires in the pile of faceEdges
    std::vector<TopoDS_Wire> sortedWires;
    EdgeWalker eWalker;
    sortedWires = eWalker.execute(newEdges);

    params.progress->setProgress(params.progress->progress() + 10);

    if (sortedWires.empty()) {
        Base::Console().Warning(
            "DVP::extractFaces - %s -Can't make faces from projected edges\n",
            params.featureName.c_str());
        return;
    }
    else {
        std::vector<TopoDS_Wire>::iterator itWire = sortedWires.begin();
        for (; itWire != sortedWires.end(); itWire++) {
            //version 1: 1 wire/face - no voids in face
            TechDraw::FacePtr f(std::make_shared<TechDraw::Face>());
            const TopoDS_Wire& wire = (*itWire);
            TechDraw::Wire* w = new TechDraw::Wire(wire, params.allowCrazyEdges);
            f->wires.push_back(w);
            params.faces->push_back(f);
        }
    }
}

//continue processing after extractFaces thread completes
void DrawViewPart::onFacesFinished(std::shared_ptr<std::vector<FacePtr>> faces)
{
    //    Base::Console().Message("DVP::onFacesFinished() - %s\n", getNameInDocument());
    waitingForFaces(false);
    m_progress.reset();

    if (m_geometryObject) {
        m_geometryObject->setFaces(std::move(*faces));
        //the faces were found in a worker; naming them reads the edges, so it
        //happens here on the main thread, against the same edges the face
        //finder was given
        m_geometryObject->nameFaceGeometry(m_geometryObject->getVisibleFaceEdges(
            SmoothVisible.getValue(), SeamVisible.getValue()));
        // the faces are numbered by area: measured now they exist, before
        // a hatch or a centre line moves
        if (hasReferences()) {
            m_keysNow["Face"] = keysOf(*m_geometryObject, "Face", m_tableCentre);
            if (m_hasFacesBefore && renumbered(m_facesBefore, m_keysNow["Face"])) {
                m_renumbered.insert("Face");
            }
            m_hasFacesBefore = false;
            m_facesBefore = ElementKeys();
            measureReferences(true);
        }
    }

    // Now we can recompute Dimensions and do other tasks possibly depending on Face extraction
    postFaceExtractionTasks();

    // the geometry is complete here -- HLR, the cosmetics postHlrTasks
    // added, the faces and the centerlines that needed them
    captureGeometry();
    noteMade();

    abortMakeGeometry();

    bumpGeometryRevision();
}

//retrieve all the face hatches associated with this dvp
std::vector<TechDraw::DrawHatch*> DrawViewPart::getHatches() const
{
    std::vector<TechDraw::DrawHatch*> result;
    std::vector<App::DocumentObject*> children = getInList();
    for (auto& child : children) {
        if (child->isDerivedFrom<DrawHatch>() && !child->isRemoving()) {
            TechDraw::DrawHatch* hatch = dynamic_cast<TechDraw::DrawHatch*>(child);
            result.push_back(hatch);
        }
    }
    return result;
}

//retrieve all the geometric hatches associated with this dvp
std::vector<TechDraw::DrawGeomHatch*> DrawViewPart::getGeomHatches() const
{
    std::vector<TechDraw::DrawGeomHatch*> result;
    std::vector<App::DocumentObject*> children = getInList();
    for (auto& child : children) {
        if (child->isDerivedFrom<DrawGeomHatch>()
            && !child->isRemoving()) {
            TechDraw::DrawGeomHatch* geom = dynamic_cast<TechDraw::DrawGeomHatch*>(child);
            result.push_back(geom);
        }
    }
    return result;
}

//return *unique* list of Dimensions which reference this DVP
//if the dimension has two references to this dvp, it will appear twice in
//the inlist
std::vector<TechDraw::DrawViewDimension*> DrawViewPart::getDimensions() const
{
    std::vector<TechDraw::DrawViewDimension*> result;
    std::vector<App::DocumentObject*> children = getInList();
    std::sort(children.begin(), children.end(), std::less<>());
    std::vector<App::DocumentObject*>::iterator newEnd =
        std::unique(children.begin(), children.end());
    for (std::vector<App::DocumentObject*>::iterator it = children.begin(); it != newEnd; ++it) {
        if ((*it)->isDerivedFrom<DrawViewDimension>()) {
            TechDraw::DrawViewDimension* dim = dynamic_cast<TechDraw::DrawViewDimension*>(*it);
            result.push_back(dim);
        }
    }
    return result;
}

std::vector<TechDraw::DrawViewBalloon*> DrawViewPart::getBalloons() const
{
    std::vector<TechDraw::DrawViewBalloon*> result;
    std::vector<App::DocumentObject*> children = getInList();
    std::sort(children.begin(), children.end(), std::less<>());
    std::vector<App::DocumentObject*>::iterator newEnd =
        std::unique(children.begin(), children.end());
    for (std::vector<App::DocumentObject*>::iterator it = children.begin(); it != newEnd; ++it) {
        if ((*it)->isDerivedFrom<DrawViewBalloon>()) {
            TechDraw::DrawViewBalloon* balloon = dynamic_cast<TechDraw::DrawViewBalloon*>(*it);
            result.push_back(balloon);
        }
    }
    return result;
}

const std::vector<TechDraw::VertexPtr> DrawViewPart::getVertexGeometry() const
{
    if (m_geometryObject) {
        return m_geometryObject->getVertexGeometry();
    }
    return std::vector<TechDraw::VertexPtr>();
}


//! TechDraw vertex names run from 0 to n-1
TechDraw::VertexPtr DrawViewPart::getVertex(std::string vertexName) const
{
    const std::vector<TechDraw::VertexPtr> allVertex(DrawViewPart::getVertexGeometry());
    size_t iTarget = DrawUtil::getIndexFromName(vertexName);
    if (allVertex.empty()) {
        //should not happen
        THROWM(Base::IndexError, "DVP::getVertex - No vertices found.")
    }
    if (iTarget >= allVertex.size()) {
        //should not happen
        THROWM(Base::IndexError, "DVP::getVertex - Vertex not found.")
    }

    return allVertex.at(iTarget);
}

//! returns existing BaseGeom of 2D Edge
//! TechDraw edge names run from 0 to n-1
TechDraw::BaseGeomPtr DrawViewPart::getEdge(std::string edgeName) const
{
    const std::vector<TechDraw::BaseGeomPtr>& geoms = getEdgeGeometry();
    if (geoms.empty()) {
        //should not happen
        THROWM(Base::IndexError, "DVP::getEdge - No edges found.")
    }
    size_t iEdge = DrawUtil::getIndexFromName(edgeName);
    if ((unsigned)iEdge >= geoms.size()) {
        THROWM(Base::IndexError, "DVP::getEdge - Edge not found.")
    }
    return geoms.at(iEdge);
}


//! returns existing 2d Face
//! TechDraw face names run from 0 to n-1
TechDraw::FacePtr DrawViewPart::getFace(std::string faceName) const
{
    const std::vector<TechDraw::FacePtr>& faces = getFaceGeometry();
    if (faces.empty()) {
        //should not happen
        THROWM(Base::IndexError, "DVP::getFace - No faces found.")
    }
    size_t iFace = DrawUtil::getIndexFromName(faceName);
    if (iFace >= faces.size()) {
        THROWM(Base::IndexError, "DVP::getFace - Face not found.")
    }
    return faces.at(iFace);
}


TopoDS_Face DrawViewPart::getFaceWithHoles(const std::string& faceName) const
{
    const std::vector<TechDraw::FacePtr> faces = getFaceGeometry();
    const int index = DrawUtil::getIndexFromName(faceName);
    if (index < 0 || std::size_t(index) >= faces.size()) {
        THROWM(Base::IndexError, "DVP::getFaceWithHoles - Face not found.")
    }
    return GeometryUtils::faceWithHoles(faces, std::size_t(index));
}

//! the name the element subName refers to carries, or nothing
std::string DrawViewPart::getGeometryName(const std::string& subName) const
{
    int idx = DrawUtil::getIndexFromName(subName);
    if (idx < 0) {
        return {};
    }
    std::string geomType = DrawUtil::getGeomTypeFromName(subName);

    if (geomType == "Edge") {
        const BaseGeomPtrVector edges = getEdgeGeometry();
        if (idx < int(edges.size()) && edges.at(idx)) {
            return edges.at(idx)->getHlrName();
        }
    }
    else if (geomType == "Vertex") {
        const std::vector<TechDraw::VertexPtr> verts = getVertexGeometry();
        if (idx < int(verts.size()) && verts.at(idx)) {
            return verts.at(idx)->getHlrName();
        }
    }
    else if (geomType == "Face") {
        const std::vector<TechDraw::FacePtr> faces = getFaceGeometry();
        if (idx < int(faces.size()) && faces.at(idx)) {
            return faces.at(idx)->getHlrName();
        }
    }

    return {};
}

//! the element that carries geometryName now, as a reference into this view
std::string DrawViewPart::getGeometryReference(const std::string& geometryName) const
{
    if (geometryName.empty()) {
        return {};
    }

    //the tag the name ends with says which pile to look in, so a name never
    //matches an element of the wrong kind
    if (geometryName.find(";HLRF:") != std::string::npos) {
        const std::vector<TechDraw::FacePtr> faces = getFaceGeometry();
        for (size_t i = 0; i < faces.size(); i++) {
            if (faces.at(i) && faces.at(i)->getHlrName() == geometryName) {
                return DrawUtil::makeGeomName("Face", int(i));
            }
        }
    }
    else if (geometryName.find(";HLRV:") != std::string::npos
             || geometryName.find(";HLRC:") != std::string::npos) {
        const std::vector<TechDraw::VertexPtr> verts = getVertexGeometry();
        for (size_t i = 0; i < verts.size(); i++) {
            if (verts.at(i) && verts.at(i)->getHlrName() == geometryName) {
                return DrawUtil::makeGeomName("Vertex", int(i));
            }
        }
    }
    else if (geometryName.find(";HLR:") != std::string::npos) {
        const BaseGeomPtrVector edges = getEdgeGeometry();
        for (size_t i = 0; i < edges.size(); i++) {
            if (edges.at(i) && edges.at(i)->getHlrName() == geometryName) {
                return DrawUtil::makeGeomName("Edge", int(i));
            }
        }
    }

    return {};
}

//! one name per subName, empty where the element has none
std::vector<std::string> DrawViewPart::geometryNamesOf(const App::DocumentObject* obj,
                                                       const std::vector<std::string>& subNames)
{
    std::vector<std::string> names;
    auto dvp = dynamic_cast<const DrawViewPart*>(obj);
    for (auto& subName : subNames) {
        names.push_back(dvp ? dvp->getGeometryName(subName) : std::string());
    }
    return names;
}

std::string DrawViewPart::geometrySignature(const std::string& subName) const
{
    std::string kind;
    try {
        if (DrawUtil::getIndexFromName(subName) < 0) {
            return {};
        }
        kind = DrawUtil::getGeomTypeFromName(subName);
    }
    catch (const Base::Exception&) {
        return {};
    }
    const double scale = getScale();
    if (scale <= 0.0 || (kind != "Vertex" && kind != "Edge" && kind != "Face")) {
        return {};
    }
    TopoDS_Shape shape;
    try {
        // the element as the view has it, scaled and rotated
        ReferenceEntry entry(const_cast<DrawViewPart*>(this), subName);
        shape = entry.getGeometry();
    }
    catch (const Base::Exception&) {
        return {};
    }
    catch (const Standard_Failure&) {
        return {};
    }
    if (shape.IsNull()) {
        return {};
    }
    // into the frame a reference is kept in: neither the view's scale nor
    // its rotation moves it
    shape = ShapeUtils::scaleShape(shape, 1.0 / scale);
    shape = ReferenceEntry::unrotateForView(Part::TopoShape(shape), *this).getShape();

    std::ostringstream out;
    out.precision(10);
    auto put = [&out](const gp_Pnt& p) { out << ' ' << p.X() << ' ' << p.Y() << ' ' << p.Z(); };
    try {
        if (shape.ShapeType() == TopAbs_VERTEX) {
            out << 'V';
            put(BRep_Tool::Pnt(TopoDS::Vertex(shape)));
        }
        else if (shape.ShapeType() == TopAbs_EDGE) {
            BRepAdaptor_Curve curve(TopoDS::Edge(shape));
            const double first = curve.FirstParameter();
            const double last = curve.LastParameter();
            out << 'E';
            put(curve.Value(first));
            put(curve.Value(last));
            put(curve.Value((first + last) / 2.0));
        }
        else if (shape.ShapeType() == TopAbs_FACE) {
            GProp_GProps props;
            BRepGProp::SurfaceProperties(shape, props);
            out << 'F' << ' ' << props.Mass();
            put(props.CentreOfMass());
        }
        else {
            return {};
        }
    }
    catch (const Standard_Failure&) {
        return {};
    }
    // the centre the numbers were taken under (geometrySignature() in the
    // header): an older build reads the numbers and stops here
    const Base::Vector3d centre = getOriginalCentroid();
    out << " @ " << centre.x << ' ' << centre.y << ' ' << centre.z;
    return out.str();
}

std::string DrawViewPart::untagSignature(const std::string& signature, Base::Vector3d* centre,
                                         bool* tagged)
{
    if (tagged) {
        *tagged = false;
    }
    const auto at = signature.find(" @ ");
    if (at == std::string::npos) {
        return signature;
    }
    std::istringstream in(signature.substr(at + 3));
    double x {}, y {}, z {};
    if (in >> x >> y >> z) {
        if (centre) {
            *centre = Base::Vector3d(x, y, z);
        }
        if (tagged) {
            *tagged = true;
        }
    }
    return signature.substr(0, at);
}

Base::Vector3d DrawViewPart::centringShift(const Base::Vector3d& writtenUnder) const
{
    // a signature's point is projectPoint(p - c) in the unscaled, unrotated
    // frame: the same p taken under another centre differs by the centres'
    // projections
    Base::Vector3d shift = projectPoint(writtenUnder) - projectPoint(getOriginalCentroid());
    shift.z = 0.0;
    return shift;
}

bool DrawViewPart::sameSaved(const std::vector<std::string>& fresh,
                             const std::vector<std::string>& stored) const
{
    if (fresh.size() != stored.size()) {
        return false;
    }
    for (size_t i = 0; i < fresh.size(); i++) {
        const std::string& a = fresh.at(i);
        const std::string& b = stored.at(i);
        if (a == b || untagSignature(a) == untagSignature(b)) {
            continue;
        }
        if (a.empty() || b.empty() || !signatureMatches(a, b)) {
            return false;
        }
    }
    return true;
}

bool DrawViewPart::signatureMatches(const std::string& now, const std::string& saved) const
{
    Base::Vector3d writtenUnder;
    bool tagged = false;
    const std::string value = untagSignature(saved, &writtenUnder, &tagged);
    const std::string current = untagSignature(now);
    if (!tagged || value.empty()) {
        // written before signatures carried their centre: as it always was,
        // in the frame of now -- not tried in any other (a match in a frame
        // it was not written in would be a coincidence)
        return sameSignature(current, value);
    }
    // the saved value moved into the frame `now` was taken in
    const Base::Vector3d shift = centringShift(writtenUnder);
    std::istringstream in(value.substr(1));
    std::vector<double> numbers;
    double number {};
    while (in >> number) {
        numbers.push_back(number);
    }
    // a face's first number is its area; the rest are points, three at a time
    const size_t first = value[0] == 'F' ? 1 : 0;
    if (numbers.size() < first || (numbers.size() - first) % 3 != 0) {
        return false;
    }
    std::ostringstream moved;
    moved.precision(10);
    moved << value[0];
    for (size_t i = 0; i < numbers.size(); i++) {
        double v = numbers.at(i);
        if (i >= first) {
            const size_t axis = (i - first) % 3;
            v += axis == 0 ? shift.x : axis == 1 ? shift.y : shift.z;
        }
        moved << ' ' << v;
    }
    return sameSignature(current, moved.str());
}

std::vector<std::string> DrawViewPart::geometrySignaturesOf(const App::DocumentObject* obj,
                                                            const std::vector<std::string>& subNames)
{
    std::vector<std::string> signatures;
    auto dvp = dynamic_cast<const DrawViewPart*>(obj);
    for (auto& subName : subNames) {
        signatures.push_back(dvp ? dvp->geometrySignature(subName) : std::string());
    }
    return signatures;
}

bool DrawViewPart::sameSignature(const std::string& a, const std::string& b)
{
    if (a.empty() || b.empty() || a[0] != b[0]) {
        return false;
    }
    auto read = [](const std::string& text) {
        std::istringstream in(text.substr(1));
        std::vector<double> values;
        double value;
        while (in >> value) {
            values.push_back(value);
        }
        return values;
    };
    const std::vector<double> va = read(a);
    const std::vector<double> vb = read(b);
    if (va.size() != vb.size() || va.empty()) {
        return false;
    }
    auto point = [](const std::vector<double>& v, size_t at) {
        return gp_Pnt(v.at(at), v.at(at + 1), v.at(at + 2));
    };
    switch (a[0]) {
        case 'V':
            return va.size() == 3 && point(va, 0).IsEqual(point(vb, 0), EWTOLERANCE);
        case 'E': {
            if (va.size() != 9 || !point(va, 6).IsEqual(point(vb, 6), EWTOLERANCE)) {
                return false;
            }
            // the same edge, run either way
            bool along = point(va, 0).IsEqual(point(vb, 0), EWTOLERANCE)
                && point(va, 3).IsEqual(point(vb, 3), EWTOLERANCE);
            bool against = point(va, 0).IsEqual(point(vb, 3), EWTOLERANCE)
                && point(va, 3).IsEqual(point(vb, 0), EWTOLERANCE);
            return along || against;
        }
        case 'F': {
            if (va.size() != 4) {
                return false;
            }
            const double area = std::max(std::fabs(va[0]), std::fabs(vb[0]));
            return std::fabs(va[0] - vb[0]) <= std::max(1e-5 * area, EWTOLERANCE * EWTOLERANCE)
                && point(va, 1).IsEqual(point(vb, 1), 10.0 * EWTOLERANCE);
        }
        default:
            return false;
    }
}

std::vector<std::string> DrawViewPart::mergeSaved(const std::vector<std::string>& fresh,
                                                  const std::vector<std::string>& saved,
                                                  const std::vector<ReferenceNameMatch>& keep)
{
    if (saved.size() != fresh.size()) {
        // while the view has nothing projected there is nothing to record, and
        // recording nothing would throw away what the document brought with it
        bool any = std::any_of(fresh.begin(), fresh.end(),
                               [](const std::string& item) { return !item.empty(); });
        return any || saved.empty() ? fresh : saved;
    }
    std::vector<std::string> merged = fresh;
    for (size_t i = 0; i < merged.size(); i++) {
        bool kept = std::any_of(keep.begin(), keep.end(), [i](const ReferenceNameMatch& m) {
            return m.index == int(i);
        });
        if (merged[i].empty() || kept) {
            merged[i] = saved[i];
        }
    }
    return merged;
}

std::vector<std::string> DrawViewPart::savedForReferences(const std::vector<std::string>& saved,
                                                          const std::vector<std::string>& before,
                                                          const std::vector<std::string>& now)
{
    if (saved.size() != before.size()) {
        return saved;
    }
    std::vector<std::string> result(now.size());
    std::vector<bool> taken(before.size(), false);
    for (size_t i = 0; i < now.size(); i++) {
        for (size_t j = 0; j < before.size(); j++) {
            if (!taken[j] && before[j] == now[i]) {
                result[i] = saved[j];
                taken[j] = true;
                break;
            }
        }
    }
    return result;
}

bool DrawViewPart::nameFollowsItsElement(const std::string& geometryName)
{
    if (geometryName.empty()) {
        return false;
    }
    if (geometryName.find("SectionPlane;") != std::string::npos) {
        return false;
    }
    // a bare element number where a mapped name would be: "Edge23;...",
    // "Vertex4;...", "Face2;..."
    for (const char* kind : {"Edge", "Vertex", "Face"}) {
        const size_t length = strlen(kind);
        if (geometryName.compare(0, length, kind) == 0) {
            size_t i = length;
            while (i < geometryName.size() && std::isdigit(static_cast<unsigned char>(geometryName[i]))) {
                i++;
            }
            if (i > length && (i == geometryName.size() || geometryName[i] == ';')) {
                return false;
            }
        }
    }
    return true;
}

namespace
{
//! The map from the drawing's frame (scaled, rotated) into the frame
//! references are kept in (unscaled, unrotated): taken from what
//! ReferenceEntry does to a shape, once, so the two cannot differ
struct CanonicalFrame
{
    gp_Pnt origin;
    gp_Vec xImage;
    gp_Vec yImage;
    double areaScale {1.0};
    gp_Pnt apply(const gp_Pnt& p) const
    {
        return origin.Translated(xImage * p.X() + yImage * p.Y());
    }
};

CanonicalFrame canonicalFrame(const DrawViewPart& view)
{
    const double scale = view.getScale();
    auto image = [&](double x, double y) {
        TopoDS_Shape vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(x, y, 0.0)).Vertex();
        vertex = ShapeUtils::scaleShape(vertex, 1.0 / scale);
        vertex = ReferenceEntry::unrotateForView(Part::TopoShape(vertex), view).getShape();
        return BRep_Tool::Pnt(TopoDS::Vertex(vertex));
    };
    CanonicalFrame frame;
    frame.origin = image(0.0, 0.0);
    frame.xImage = gp_Vec(frame.origin, image(1.0, 0.0));
    frame.yImage = gp_Vec(frame.origin, image(0.0, 1.0));
    frame.areaScale = 1.0 / (scale * scale);
    return frame;
}

//! a number of a key: to a tenth of a micron of the model, so that the same
//! element made twice has the same key
long long keyNumber(double value)
{
    return std::llround(value * 1.0e4);
}

//! kind 'E': points are the two ends and the middle -- the ends in either
//! order, an edge made again may run the other way; 'V': the point; 'F':
//! the area, then the centre of mass. `shift` takes them out of the centring.
std::string makeKey(char kind, double area, std::vector<gp_Pnt> points, const gp_Vec& shift)
{
    std::vector<std::pair<long long, long long>> xy;
    for (auto& point : points) {
        xy.emplace_back(keyNumber(point.X() + shift.X()), keyNumber(point.Y() + shift.Y()));
    }
    if (kind == 'E' && xy.size() == 3 && xy.at(1) < xy.at(0)) {
        std::swap(xy.at(0), xy.at(1));
    }
    std::ostringstream out;
    out << kind;
    if (kind == 'F') {
        out << ' ' << keyNumber(area);
    }
    for (auto& [x, y] : xy) {
        out << ' ' << x << ' ' << y;
    }
    return out.str();
}

//! points and area of a shape, in the frame it is in
bool shapePoints(const TopoDS_Shape& shape, char& kind, double& area, std::vector<gp_Pnt>& points)
{
    if (shape.IsNull()) {
        return false;
    }
    try {
        if (shape.ShapeType() == TopAbs_VERTEX) {
            kind = 'V';
            points.push_back(BRep_Tool::Pnt(TopoDS::Vertex(shape)));
            return true;
        }
        if (shape.ShapeType() == TopAbs_EDGE) {
            BRepAdaptor_Curve curve(TopoDS::Edge(shape));
            const double first = curve.FirstParameter();
            const double last = curve.LastParameter();
            kind = 'E';
            points.push_back(curve.Value(first));
            points.push_back(curve.Value(last));
            points.push_back(curve.Value((first + last) / 2.0));
            return true;
        }
        if (shape.ShapeType() == TopAbs_FACE) {
            GProp_GProps props;
            BRepGProp::SurfaceProperties(shape, props);
            kind = 'F';
            area = props.Mass();
            points.push_back(props.CentreOfMass());
            return true;
        }
    }
    catch (const Standard_Failure&) {
    }
    return false;
}
}  // namespace

std::string DrawViewPart::geometryKey(const TopoDS_Shape& canonical,
                                      const Base::Vector3d& centre) const
{
    char kind = 0;
    double area = 0.0;
    std::vector<gp_Pnt> points;
    if (!shapePoints(canonical, kind, area, points)) {
        return {};
    }
    // a point kept is projectPoint(p - c): projectPoint(c) put back makes it
    // the same whatever the centre
    Base::Vector3d shift = projectPoint(centre);
    return makeKey(kind, area, points, gp_Vec(shift.x, shift.y, 0.0));
}

std::string DrawViewPart::geometryKey(const std::string& signature) const
{
    Base::Vector3d centre = getOriginalCentroid();
    const std::string value = untagSignature(signature, &centre);
    if (value.empty()) {
        return {};
    }
    std::istringstream in(value.substr(1));
    std::vector<double> numbers;
    double number {};
    while (in >> number) {
        numbers.push_back(number);
    }
    const char kind = value[0];
    const size_t first = kind == 'F' ? 1 : 0;
    if (numbers.size() <= first || (numbers.size() - first) % 3 != 0) {
        return {};
    }
    std::vector<gp_Pnt> points;
    for (size_t i = first; i + 2 < numbers.size(); i += 3) {
        points.emplace_back(numbers.at(i), numbers.at(i + 1), numbers.at(i + 2));
    }
    Base::Vector3d shift = projectPoint(centre);
    return makeKey(kind, first ? numbers.at(0) : 0.0, points, gp_Vec(shift.x, shift.y, 0.0));
}

DrawViewPart::ElementKeys DrawViewPart::keysOf(TechDraw::GeometryObject& table,
                                               const std::string& kind,
                                               const Base::Vector3d& centre) const
{
    ElementKeys keys;
    const CanonicalFrame frame = canonicalFrame(*this);
    Base::Vector3d centred = projectPoint(centre);
    const gp_Vec shift(centred.x, centred.y, 0.0);
    // a shape of the drawing, into the kept frame, as a key
    auto keyOf = [&](const TopoDS_Shape& shape) {
        char type = 0;
        double area = 0.0;
        std::vector<gp_Pnt> points;
        if (!shapePoints(shape, type, area, points)) {
            return std::string();
        }
        for (auto& point : points) {
            point = frame.apply(point);
        }
        return makeKey(type, area * frame.areaScale, points, shift);
    };
    try {
        if (kind == "Edge") {
            for (auto& edge : table.getEdgeGeometry()) {
                // projected edges only: a cosmetic edge or a centre line
                // keeps itself
                keys.byIndex.push_back(edge && edge->source() == SourceType::GEOM
                                           ? keyOf(edge->getOCCEdge())
                                           : std::string());
            }
        }
        else if (kind == "Vertex") {
            for (auto& vertex : table.getVertexGeometry()) {
                keys.byIndex.push_back(vertex && !vertex->getCosmetic()
                                           ? keyOf(vertex->getOCCVertex())
                                           : std::string());
            }
        }
        else if (kind == "Face") {
            for (auto& face : table.getFaceGeometry()) {
                keys.byIndex.push_back(face ? keyOf(face->toOccFace()) : std::string());
            }
        }
    }
    catch (const Standard_Failure&) {
        return {};
    }
    catch (const Base::Exception&) {
        return {};
    }
    // a key two elements share tells neither: left out (a coincident pair)
    std::unordered_map<std::string, int> count;
    for (auto& key : keys.byIndex) {
        if (!key.empty()) {
            count[key]++;
        }
    }
    for (size_t i = 0; i < keys.byIndex.size(); i++) {
        const std::string& key = keys.byIndex.at(i);
        if (!key.empty() && count[key] == 1) {
            keys.unique[key] = int(i);
        }
    }
    return keys;
}

bool DrawViewPart::renumbered(const ElementKeys& before, const ElementKeys& after)
{
    for (auto& [key, index] : before.unique) {
        auto found = after.unique.find(key);
        if (found != after.unique.end() && found->second != index) {
            return true;
        }
    }
    return false;
}

bool DrawViewPart::hasReferences() const
{
    return !getDimensions().empty() || !getHatches().empty() || !getGeomHatches().empty()
        || !CenterLines.getValues().empty() || !GeomFormats.getValues().empty();
}

void DrawViewPart::measureRenumbering(const GeometryObjectPtr& before,
                                      const Base::Vector3d& centreBefore)
{
    m_renumbered.clear();
    m_keysNow.clear();
    m_hasFacesBefore = false;
    m_facesBefore = ElementKeys();
    m_measured.clear();
    // nothing refers to the elements by number: nothing to measure for
    if (!m_geometryObject || !hasReferences()) {
        return;
    }
    // with no table before -- the first making, or one that replaced a
    // making aborted before it ended (an open's, by the recompute that
    // follows it) -- the references are the only evidence
    m_measured = before ? "table" : "references";
    for (const char* kind : {"Edge", "Vertex"}) {
        m_keysNow[kind] = keysOf(*m_geometryObject, kind, m_tableCentre);
        if (before && renumbered(keysOf(*before, kind, centreBefore), m_keysNow[kind])) {
            m_renumbered.insert(kind);
        }
    }
    // the faces of this making are found after: kept to compare them with
    if (before && !before->getFaceGeometry().empty()) {
        m_facesBefore = keysOf(*before, "Face", centreBefore);
        m_hasFacesBefore = true;
    }
    if (!m_renumbered.empty()) {
        Base::Console().Log("DVP - %s: this making renumbered its %s\n", getNameInDocument(),
                            m_renumbered.count("Edge") ? "edges" : "vertices");
    }
}

void DrawViewPart::measureReferences(bool faces)
{
    if (m_keysNow.empty()) {
        return;
    }
    for (auto& dimension : getDimensions()) {
        dimension->noteReferences(this, faces);
    }
    auto noteAll = [this](const std::vector<std::string>& subNames,
                          const std::vector<std::string>& signatures) {
        if (subNames.size() != signatures.size()) {
            return;
        }
        for (size_t i = 0; i < subNames.size(); i++) {
            noteReference(subNames.at(i), geometryKey(signatures.at(i)));
        }
    };
    if (faces) {
        for (auto& hatch : getHatches()) {
            if (hatch->Source.getValue() == this) {
                noteAll(hatch->Source.getSubValues(), hatch->SavedGeometry.getValues());
            }
        }
        for (auto& hatch : getGeomHatches()) {
            if (hatch->Source.getValue() == this) {
                noteAll(hatch->Source.getSubValues(), hatch->SavedGeometry.getValues());
            }
        }
    }
    for (auto& line : CenterLines.getValues()) {
        if (!line) {
            continue;
        }
        if (faces) {
            noteAll(line->m_faces, line->m_faceGeometry);
        }
        else {
            noteAll(line->m_edges, line->m_edgeGeometry);
            noteAll(line->m_verts, line->m_vertGeometry);
        }
    }
    if (!faces) {
        for (auto& format : GeomFormats.getValues()) {
            if (format && format->m_geomIndex >= 0 && !format->m_geomSignature.empty()) {
                noteReference(DrawUtil::makeGeomName("Edge", format->m_geomIndex),
                              geometryKey(format->m_geomSignature));
            }
        }
    }
}

void DrawViewPart::noteReference(const std::string& subName, const std::string& key)
{
    if (key.empty()) {
        return;
    }
    std::string kind;
    int index = -1;
    try {
        kind = DrawUtil::getGeomTypeFromName(subName);
        index = DrawUtil::getIndexFromName(subName);
    }
    catch (const Base::Exception&) {
        return;
    }
    auto keys = m_keysNow.find(kind);
    if (keys == m_keysNow.end()) {
        return;
    }
    if (index >= 0 && index < int(keys->second.byIndex.size())
        && keys->second.byIndex.at(index) == key) {
        return;
    }
    auto found = keys->second.unique.find(key);
    if (found != keys->second.unique.end() && found->second != index) {
        if (m_renumbered.insert(kind).second) {
            Base::Console().Log("DVP - %s: a reference on %s is found again at %s%d: "
                                "renumbered\n",
                                getNameInDocument(), subName.c_str(), kind.c_str(),
                                found->second);
        }
    }
}

bool DrawViewPart::wasRenumbered(const std::string& kind) const
{
    return m_renumbered.count(kind) != 0;
}

int DrawViewPart::findByKey(const std::string& kind, const std::string& key) const
{
    auto keys = m_keysNow.find(kind);
    if (key.empty() || keys == m_keysNow.end()) {
        return -1;
    }
    auto found = keys->second.unique.find(key);
    return found == keys->second.unique.end() ? -1 : found->second;
}

std::string DrawViewPart::keyAt(const std::string& subName) const
{
    try {
        auto keys = m_keysNow.find(DrawUtil::getGeomTypeFromName(subName));
        const int index = DrawUtil::getIndexFromName(subName);
        if (keys != m_keysNow.end() && index >= 0
            && index < int(keys->second.byIndex.size())) {
            return keys->second.byIndex.at(index);
        }
    }
    catch (const Base::Exception&) {
    }
    return {};
}

bool DrawViewPart::nameVouches(const std::string& savedName, const std::string& subName) const
{
    const std::string named =
        savedName.empty() ? std::string() : getGeometryReference(savedName);
    if (!named.empty() && named != subName) {
        // its name is another element's now: not this one's to vouch for
        return false;
    }
    std::string kind;
    try {
        kind = DrawUtil::getGeomTypeFromName(subName);
    }
    catch (const Base::Exception&) {
        return false;
    }
    if (!wasRenumbered(kind)) {
        // the numbers stayed: the element at its number is its element,
        // changed by the model
        return true;
    }
    // renumbered: only a name that follows its element says which it is
    return !named.empty() && nameFollowsItsElement(savedName);
}

bool DrawViewPart::vouchesByNumberAlone(const std::string& savedName,
                                        const std::string& subName) const
{
    if (!m_drawingUnchecked) {
        return false;
    }
    const std::string named =
        savedName.empty() ? std::string() : getGeometryReference(savedName);
    return named != subName || !nameFollowsItsElement(savedName);
}

std::vector<ReferenceNameMatch>
DrawViewPart::repointByName(const App::DocumentObject* obj,
                            const std::vector<std::string>& geometryNames,
                            const std::vector<std::string>& signatures,
                            std::vector<std::string>& subNames,
                            bool takeNameOnly,
                            bool* moved,
                            std::vector<ReferenceNameMatch>* lost)
{
    std::vector<ReferenceNameMatch> nameOnly;
    if (moved) {
        *moved = false;
    }
    auto dvp = dynamic_cast<const DrawViewPart*>(obj);
    if (!dvp || geometryNames.size() != subNames.size()) {
        //out of step with the references, so we can not tell which name
        //belongs to which
        return nameOnly;
    }
    // a signature list out of step is no signature at all
    const bool haveSignatures = signatures.size() == subNames.size();

    // the one element of `kind` with the signature, if there is just one
    auto search = [dvp](const std::string& kind, const std::string& signature) {
        size_t count = 0;
        if (kind == "Edge") {
            count = dvp->getEdgeGeometry().size();
        }
        else if (kind == "Vertex") {
            count = dvp->getVertexGeometry().size();
        }
        else if (kind == "Face") {
            count = dvp->getFaceGeometry().size();
        }
        std::string found;
        for (size_t i = 0; i < count; i++) {
            std::string candidate = DrawUtil::makeGeomName(kind, int(i));
            if (dvp->signatureMatches(dvp->geometrySignature(candidate), signature)) {
                if (!found.empty()) {
                    return std::string();
                }
                found = candidate;
            }
        }
        return found;
    };

    for (size_t i = 0; i < subNames.size(); i++) {
        const std::string signature = haveSignatures ? signatures.at(i) : std::string();
        const std::string& current = subNames.at(i);
        std::string byName = geometryNames.at(i).empty()
            ? std::string()
            : dvp->getGeometryReference(geometryNames.at(i));
        auto take = [&](const std::string& subName) {
            subNames.at(i) = subName;
            if (moved) {
                *moved = true;
            }
        };

        if (!byName.empty() && byName != current) {
            if (dvp->signatureMatches(dvp->geometrySignature(byName), signature)) {
                take(byName);
                continue;
            }
            if (dvp->signatureMatches(dvp->geometrySignature(current), signature)) {
                // the geometry says it is where it was; its name has moved on
                continue;
            }
        }
        else if (signature.empty()
                 || dvp->signatureMatches(dvp->geometrySignature(current), signature)) {
            // nothing to tell otherwise by, or where it was
            continue;
        }
        else if (byName == current && dvp->nameVouches(geometryNames.at(i), current)) {
            // where its name is, a name that says so here (nameVouches():
            // a positional one does not where the view was renumbered)
            continue;
        }

        std::string kind;
        try {
            kind = DrawUtil::getGeomTypeFromName(current);
        }
        catch (const Base::Exception&) {
        }
        std::string byGeometry = signature.empty() ? std::string() : search(kind, signature);
        if (!byGeometry.empty()) {
            if (byGeometry != current) {
                take(byGeometry);
            }
            continue;
        }
        if (!byName.empty() && byName != current) {
            nameOnly.push_back({int(i), current, byName, false});
            if (takeNameOnly) {
                take(byName);
            }
        }
        else if (lost && !dvp->nameVouches(geometryNames.at(i), current)) {
            // not where it was, found nowhere, and nothing says the element
            // at its number is its own: the view was renumbered
            // (docs/TechDrawErrors.md 5)
            lost->push_back({int(i), current, std::string(), false});
        }
    }

    return nameOnly;
}

const std::vector<TechDraw::FacePtr> DrawViewPart::getFaceGeometry() const
{
    std::vector<TechDraw::FacePtr> result;
    if (waitingForFaces() || !m_geometryObject) {
        return std::vector<TechDraw::FacePtr>();
    }
    return m_geometryObject->getFaceGeometry();
}

const BaseGeomPtrVector DrawViewPart::getEdgeGeometry() const
{
    if (m_geometryObject) {
        return m_geometryObject->getEdgeGeometry();
    }
    return BaseGeomPtrVector();
}

//! returns existing BaseGeom of 2D Edge(idx)
TechDraw::BaseGeomPtr DrawViewPart::getGeomByIndex(int idx) const
{
    const std::vector<TechDraw::BaseGeomPtr>& geoms = getEdgeGeometry();
    if (geoms.empty()) {
        return nullptr;
    }
    if ((unsigned)idx >= geoms.size()) {
        Base::Console().Error("DVP::getGeomByIndex(%d) - invalid index - size: %d\n", idx,
                              geoms.size());
        return nullptr;
    }
    return geoms.at(idx);
}

//! returns existing geometry of 2D Vertex(idx)
TechDraw::VertexPtr DrawViewPart::getProjVertexByIndex(int idx) const
{
    const std::vector<TechDraw::VertexPtr>& geoms = getVertexGeometry();
    if (geoms.empty()) {
        return nullptr;
    }
    if ((unsigned)idx >= geoms.size()) {
        Base::Console().Error("DVP::getProjVertexByIndex(%d) - invalid index\n", idx);
        return nullptr;
    }
    return geoms.at(idx);
}

TechDraw::VertexPtr DrawViewPart::getProjVertexByCosTag(std::string cosTag)
{
    std::vector<TechDraw::VertexPtr> gVerts = getVertexGeometry();
    if (gVerts.empty()) {
        return nullptr;
    }

    for (auto& gv : gVerts) {
        if (gv->getCosmeticTag() == cosTag) {
            return gv;
        }
    }
    return nullptr;
}


//! returns existing geometry of 2D Face(idx)
std::vector<TechDraw::BaseGeomPtr> DrawViewPart::getFaceEdgesByIndex(int idx) const
{
    std::vector<TechDraw::BaseGeomPtr> result;
    const std::vector<TechDraw::FacePtr>& faces = getFaceGeometry();
    if (idx < (int)faces.size()) {
        TechDraw::FacePtr projFace = faces.at(idx);
        for (auto& w : projFace->wires) {
            for (auto& g : w->geoms) {
                if (g->getCosmetic()) {
                    //if g is cosmetic, we should skip it
                    continue;
                }
                else {
                    result.push_back(g);
                }
            }
        }
    }
    return result;
}

std::vector<TopoDS_Wire> DrawViewPart::getWireForFace(int idx) const
{
    std::vector<TopoDS_Wire> result;
    std::vector<TopoDS_Edge> edges;
    const std::vector<TechDraw::FacePtr>& faces = getFaceGeometry();
    TechDraw::FacePtr ourFace = faces.at(idx);
    for (auto& w : ourFace->wires) {
        edges.clear();
        for (auto& g : w->geoms) {
            edges.push_back(g->getOCCEdge());
        }
        TopoDS_Wire occwire = EdgeWalker::makeCleanWire(edges);
        result.push_back(occwire);
    }

    return result;
}

Base::BoundBox3d DrawViewPart::getBoundingBox() const { return bbox; }

double DrawViewPart::getBoxX() const
{
    Base::BoundBox3d bbx = getBoundingBox();//bbox is already scaled & centered!
    return (bbx.MaxX - bbx.MinX);
}

double DrawViewPart::getBoxY() const
{
    Base::BoundBox3d bbx = getBoundingBox();
    return (bbx.MaxY - bbx.MinY);
}

QRectF DrawViewPart::getRect() const
{
    //    Base::Console().Message("DVP::getRect() - %s\n", getNameInDocument());
    double x = getBoxX();
    double y = getBoxY();
    return QRectF(0.0, 0.0, x, y);
}

//returns a compound of all the visible projected edges
TopoDS_Shape DrawViewPart::getEdgeCompound() const
{
    BRep_Builder builder;
    TopoDS_Compound result;
    builder.MakeCompound(result);
    if (m_geometryObject) {
        if (!m_geometryObject->getVisHard().IsNull()) {
            builder.Add(result, m_geometryObject->getVisHard());
        }
        if (!m_geometryObject->getVisOutline().IsNull()) {
            builder.Add(result, m_geometryObject->getVisOutline());
        }
        if (!m_geometryObject->getVisSeam().IsNull()) {
            builder.Add(result, m_geometryObject->getVisSeam());
        }
        if (!m_geometryObject->getVisSmooth().IsNull()) {
            builder.Add(result, m_geometryObject->getVisSmooth());
        }
    }
    //check for empty compound
    if (!result.IsNull() && TopoDS_Iterator(result).More()) {
        return result;
    }
    return TopoDS_Shape();
}

// returns the (unscaled) size of the visible lines along the alignment vector.
// alignment vector is already projected onto our CS, so only has X,Y components
// used in calculating the length of a section line
double DrawViewPart::getSizeAlongVector(Base::Vector3d alignmentVector)
{
    //    Base::Console().Message("DVP::GetSizeAlongVector(%s)\n", DrawUtil::formatVector(alignmentVector).c_str());
    double alignmentAngle = atan2(alignmentVector.y, alignmentVector.x) * -1.0;
    gp_Ax2 OXYZ;//shape has already been projected and we will rotate around Z
    if (getEdgeCompound().IsNull()) {
        return 1.0;
    }
    TopoDS_Shape rotatedShape = ShapeUtils::rotateShape(getEdgeCompound(), OXYZ, alignmentAngle * 180.0 / M_PI);
    Bnd_Box shapeBox;
    shapeBox.SetGap(0.0);
    BRepBndLib::AddOptimal(rotatedShape, shapeBox);
    double xMin = 0, xMax = 0, yMin = 0, yMax = 0, zMin = 0, zMax = 0;
    shapeBox.Get(xMin, yMin, zMin, xMax, yMax, zMax);
    double shapeWidth((xMax - xMin) / getScale());
    return shapeWidth;
}

//used to project a pt (ex SectionOrigin) onto paper plane
Base::Vector3d DrawViewPart::projectPoint(const Base::Vector3d& pt, bool invert) const
{
    //    Base::Console().Message("DVP::projectPoint(%s, %d\n",
    //                            DrawUtil::formatVector(pt).c_str(), invert);
    Base::Vector3d stdOrg(0.0, 0.0, 0.0);
    gp_Ax2 viewAxis = getProjectionCS(stdOrg);
    gp_Pnt gPt(pt.x, pt.y, pt.z);

    HLRAlgo_Projector projector(viewAxis);
    gp_Pnt2d prjPnt;
    projector.Project(gPt, prjPnt);
    Base::Vector3d result(prjPnt.X(), prjPnt.Y(), 0.0);
    if (invert) {
        result = DrawUtil::invertY(result);
    }
    return result;
}

Base::Vector3d DrawViewPart::inverseProjectPoint(const Base::Vector3d& pt, bool invert) const
{
    Base::Vector3d stdOrg(0.0, 0.0, 0.0);
    gp_Ax2 viewAxis = getProjectionCS(stdOrg);
    gp_Pnt gPt(pt.x, pt.y, pt.z);

    if (invert)
        gPt.SetY(-pt.y);

    HLRAlgo_Projector projector(viewAxis);
    gPt.Transform(projector.InvertedTransformation());
    return DrawUtil::toVector3d(gPt);
}

//project an edge onto the paper plane
BaseGeomPtr DrawViewPart::projectEdge(const TopoDS_Edge& e) const
{
    Base::Vector3d stdOrg(0.0, 0.0, 0.0);
    gp_Ax2 viewAxis = getProjectionCS(stdOrg);

    gp_Pln plane(viewAxis);
    TopoDS_Face paper = BRepBuilderAPI_MakeFace(plane);
    BRepAlgo_NormalProjection projector(paper);
    projector.Add(e);
    projector.Build();
    // The projection is a compound, never an edge. A straight edge projects to
    // one edge, or to none when it runs along the view direction: the first edge
    // is the whole of it, and with none there is nothing to return.
    TopExp_Explorer expl(projector.Projection(), TopAbs_EDGE);
    if (!expl.More()) {
        return nullptr;
    }
    return BaseGeom::baseFactory(TopoDS::Edge(expl.Current()));
}

bool DrawViewPart::waitingForResult() const
{
    if (waitingForHlr() || waitingForFaces()) {
        return true;
    }
    return false;
}

bool DrawViewPart::hasGeometry(void) const
{
    if (!m_geometryObject) {
        return false;
    }

    if (waitingForHlr()) {
        return false;
    }
    const std::vector<TechDraw::VertexPtr>& verts = getVertexGeometry();
    const std::vector<TechDraw::BaseGeomPtr>& edges = getEdgeGeometry();
    if (verts.empty() && edges.empty()) {
        return false;
    }
    else {
        return true;
    }
    return false;
}

//convert a vector in local XY coords into a coordinate system in global
//coordinates aligned to the vector.
//Note that this CS may not have the ideal XDirection for the derived view
//(likely a DrawViewSection) and the user may need to adjust the XDirection
//in the derived view.
gp_Ax2 DrawViewPart::localVectorToCS(const Base::Vector3d localUnit) const
{
    //    Base::Console().Message("DVP::localVectorToCS(%s)\n", DU::formatVector((localUnit)).c_str());
    double angle = atan2(localUnit.y, localUnit.x);//radians
    gp_Ax1 rotateAxisDir(gp_Pnt(0.0, 0.0, 0.0), getProjectionCS().Direction());
    gp_Vec gOldX = getProjectionCS().XDirection();
    gp_Vec gNewDirection = gOldX.Rotated(rotateAxisDir, angle);
    gp_Vec gNewY = getProjectionCS().Direction();
    gp_Vec gNewX = (gNewDirection.Crossed(gNewY).Reversed());
    if (gNewX.IsParallel(gOldX, EWTOLERANCE)) {
        //if the X directions are parallel, the view is rotating around X, so
        //we should use the original X to prevent unwanted mirroring.
        //There might be a better choice of tolerance than EWTOLERANCE
        gNewX = gOldX;
    }

    return {gp_Pnt(0.0, 0.0, 0.0), gp_Dir(gNewDirection), gp_Dir(gNewX)};
}


Base::Vector3d DrawViewPart::localVectorToDirection(const Base::Vector3d localUnit) const
{
    //    Base::Console().Message("DVP::localVectorToDirection() - localUnit: %s\n", DrawUtil::formatVector(localUnit).c_str());
    gp_Ax2 cs = localVectorToCS(localUnit);
    return DrawUtil::toVector3d(cs.Direction());
}

gp_Ax2 DrawViewPart::getProjectionCS(const Base::Vector3d pt) const
{
    //    Base::Console().Message("DVP::getProjectionCS() - %s - %s\n", getNameInDocument(), Label.getValue());
    Base::Vector3d direction = Direction.getValue();
    gp_Dir gDir(direction.x, direction.y, direction.z);
    Base::Vector3d xDir = getXDirection();
    gp_Dir gXDir(xDir.x, xDir.y, xDir.z);
    gp_Pnt gOrg(pt.x, pt.y, pt.z);
    gp_Ax2 viewAxis(gOrg, gDir);
    try {
        viewAxis = gp_Ax2(gOrg, gDir, gXDir);
    }
    catch (...) {
        Base::Console().Warning("DVP - %s - failed to create projection CS\n", getNameInDocument());
    }
    return viewAxis;
}

gp_Ax2 DrawViewPart::getRotatedCS(const Base::Vector3d basePoint) const
{
    //    Base::Console().Message("DVP::getRotatedCS() - %s - %s\n", getNameInDocument(), Label.getValue());
    gp_Ax2 unrotated = getProjectionCS(basePoint);
    gp_Ax1 rotationAxis(DU::togp_Pnt(basePoint), unrotated.Direction());
    double angleRad = Rotation.getValue() * M_PI / 180.0;
    gp_Ax2 rotated = unrotated.Rotated(rotationAxis, -angleRad);
    return rotated;
}

gp_Ax2 DrawViewPart::getViewAxis(const Base::Vector3d& pt, const Base::Vector3d& direction,
                                 const bool flip) const
{
    (void)direction;
    (void)flip;
    Base::Console().Message("DVP::getViewAxis - deprecated. Use getProjectionCS.\n");
    return getProjectionCS(pt);
}

//TODO: make saveShape a property

Base::Vector3d DrawViewPart::getOriginalCentroid() const { return m_saveCentroid; }

Base::Vector3d DrawViewPart::getCurrentCentroid() const
{
    Part::TopoShape shape = getSourceShape();
    if (shape.isNull()) {
        return Base::Vector3d(0.0, 0.0, 0.0);
    }
    gp_Ax2 cs = getProjectionCS();
    gp_Pnt gCenter = ShapeUtils::findCentroid(shape.getShape(), cs);
    return DU::toVector3d(gCenter);
}

std::vector<DrawViewSection*> DrawViewPart::getSectionRefs() const
{
    std::vector<DrawViewSection*> result;
    std::vector<App::DocumentObject*> inObjs = getInList();
    for (auto& o : inObjs) {
        if (o->isDerivedFrom<DrawViewSection>()) {
            result.push_back(static_cast<TechDraw::DrawViewSection*>(o));
        }
    }
    return result;
}

std::vector<DrawViewDetail*> DrawViewPart::getDetailRefs() const
{
    std::vector<DrawViewDetail*> result;
    std::vector<App::DocumentObject*> inObjs = getInList();
    for (auto& o : inObjs) {
        if (o->isDerivedFrom<DrawViewDetail>()) {
            if (!o->isRemoving()) {
                result.push_back(static_cast<TechDraw::DrawViewDetail*>(o));
            }
        }
    }
    return result;
}

const BaseGeomPtrVector DrawViewPart::getVisibleFaceEdges() const
{
    if (m_geometryObject)
        return m_geometryObject->getVisibleFaceEdges(SmoothVisible.getValue(), SeamVisible.getValue());
    return BaseGeomPtrVector();
}

bool DrawViewPart::handleFaces()
{
    return Preferences::getPreferenceGroup("General")->GetBool("HandleFaces", TechDraw::TechDrawParams::defaultHandleFaces());
}

bool DrawViewPart::newFaceFinder(void)
{
    return Preferences::getPreferenceGroup("General")->GetBool("NewFaceFinder", TechDraw::TechDrawParams::defaultNewFaceFinder());
}

//! remove features that are useless without this DVP
//! hatches, geomhatches, dimensions, ...
void DrawViewPart::unsetupObject()
{
//    Base::Console().Message("DVP::unsetupObject()\n");
    nowUnsetting = true;
    App::Document* doc = getDocument();
    std::string docName = doc->getName();

    // Remove the View's Hatches from document
    std::vector<TechDraw::DrawHatch*> hatches = getHatches();
    std::vector<TechDraw::DrawHatch*>::iterator it = hatches.begin();
    for (; it != hatches.end(); it++) {
        std::string viewName = (*it)->getNameInDocument();
        Base::Interpreter().runStringArg("App.getDocument(\"%s\").removeObject(\"%s\")",
                                         docName.c_str(), viewName.c_str());
    }

    // Remove the View's GeomHatches from document
    std::vector<TechDraw::DrawGeomHatch*> gHatches = getGeomHatches();
    std::vector<TechDraw::DrawGeomHatch*>::iterator it2 = gHatches.begin();
    for (; it2 != gHatches.end(); it2++) {
        std::string viewName = (*it2)->getNameInDocument();
        Base::Interpreter().runStringArg("App.getDocument(\"%s\").removeObject(\"%s\")",
                                         docName.c_str(), viewName.c_str());
    }

    // Remove Dimensions and Balloons which reference this DVP
    // must use page->removeObject first: the page each is on, for this view is
    // on none any more when its projection group took it out before deleting it
    // (register 881)
    std::vector<TechDraw::DrawView*> onView;
    for (auto* dim : getDimensions()) {
        onView.push_back(dim);
    }
    for (auto* balloon : getBalloons()) {
        onView.push_back(balloon);
    }
    for (auto* item : onView) {
        if (TechDraw::DrawPage* page = item->findParentPage()) {
            page->removeView(item);
        }
        const char* name = item->getNameInDocument();
        if (name) {
            Base::Interpreter().runStringArg("App.getDocument(\"%s\").removeObject(\"%s\")",
                                             docName.c_str(), name);
        }
    }
}

bool DrawViewPart::checkXDirection() const
{
    //    Base::Console().Message("DVP::checkXDirection()\n");
    Base::Vector3d xDir = XDirection.getValue();
    if (DrawUtil::fpCompare(xDir.Length(), 0.0)) {
        return false;
    }
    return true;
}

Base::Vector3d DrawViewPart::getXDirection() const
{
    //    Base::Console().Message("DVP::getXDirection() - %s\n", Label.getValue());
    Base::Vector3d result(1.0, 0.0, 0.0);//default X
    App::Property* prop = getPropertyByName("XDirection");
    if (prop) {//have an XDirection property
        Base::Vector3d propVal = XDirection.getValue();
        if (DrawUtil::fpCompare(propVal.Length(), 0.0)) {//but it has no value
            Base::Vector3d dir = Direction.getValue();   //make a sensible default
            Base::Vector3d org(0.0, 0.0, 0.0);
            result = getLegacyX(org, dir);
        } else {
            result = propVal;	//normal case.  XDirection is set.
        }
    }
    else {                                        //no Property.  can this happen?
        Base::Vector3d dir = Direction.getValue();//make a sensible default
        Base::Vector3d org(0.0, 0.0, 0.0);
        result = getLegacyX(org, dir);
    }
    return result;
}

Base::Vector3d DrawViewPart::getLegacyX(const Base::Vector3d& pt, const Base::Vector3d& axis,
                                        const bool flip) const
{
    //    Base::Console().Message("DVP::getLegacyX() - %s\n", Label.getValue());
    gp_Ax2 viewAxis = ShapeUtils::legacyViewAxis1(pt, axis, flip);
    gp_Dir gXDir = viewAxis.XDirection();
    return Base::Vector3d(gXDir.X(), gXDir.Y(), gXDir.Z());
}

// reference dimensions & their vertices
// these routines may be obsolete

void DrawViewPart::updateReferenceVert(std::string tag, Base::Vector3d loc2d)
{
    for (auto& v : m_referenceVerts) {
        if (v->getTagAsString() == tag) {
            v->point(loc2d);
            break;
        }
    }
}

void DrawViewPart::addReferencesToGeom()
{
    if (!m_geometryObject)
        return;
    //    Base::Console().Message("DVP::addReferencesToGeom() - %s\n", getNameInDocument());
    std::vector<TechDraw::VertexPtr> gVerts = m_geometryObject->getVertexGeometry();
    gVerts.insert(gVerts.end(), m_referenceVerts.begin(), m_referenceVerts.end());
    m_geometryObject->setVertexGeometry(gVerts);
}

//add a vertex that is not part of the geometry, but is used by
//ex. LandmarkDimension as a reference
std::string DrawViewPart::addReferenceVertex(Base::Vector3d v)
{
    //    Base::Console().Message("DVP::addReferenceVertex(%s) - %s\n",
    //                            DrawUtil::formatVector(v).c_str(), getNameInDocument());
    std::string refTag;
    //    Base::Vector3d scaledV = v * getScale();
    //    TechDraw::Vertex* ref = new TechDraw::Vertex(scaledV);
    Base::Vector3d scaledV = v;
    TechDraw::VertexPtr ref(std::make_shared<TechDraw::Vertex>(scaledV));
    ref->isReference(true);
    refTag = ref->getTagAsString();
    m_referenceVerts.push_back(ref);
    return refTag;
}

void DrawViewPart::removeReferenceVertex(std::string tag)
{
    std::vector<TechDraw::VertexPtr> newRefVerts;
    for (auto& v : m_referenceVerts) {
        if (v->getTagAsString() != tag) {
            newRefVerts.push_back(v);
        }
        else {
            //            delete v;  //??? who deletes v?
        }
    }
    m_referenceVerts = newRefVerts;
    resetReferenceVerts();
}

void DrawViewPart::removeAllReferencesFromGeom()
{
    //    Base::Console().Message("DVP::removeAllReferencesFromGeom()\n");
    if (m_geometryObject && !m_referenceVerts.empty()) {
        std::vector<TechDraw::VertexPtr> gVerts = getVertexGeometry();
        std::vector<TechDraw::VertexPtr> newVerts;
        for (auto& gv : gVerts) {
            if (!gv->isReference()) {
                newVerts.push_back(gv);
            }
        }
        m_geometryObject->setVertexGeometry(newVerts);
    }
}

TopoDS_Shape DrawViewPart::shapeShapeIntersect(const TopoDS_Shape& shape0,
                                               const TopoDS_Shape& shape1,
                                               Handle(Message_ProgressIndicator) pi)

{
    TopoDS_Shape result;
    if (pi.IsNull()) {
        BRepAlgoAPI_Common anOp(shape0, shape1);
        anOp.SetFuzzyValue(EWTOLERANCE);
        anOp.Build();
        if (!anOp.IsDone())
            return TopoDS_Shape();
        result = anOp.Shape();//always a compound
    }
    else {
#if OCC_VERSION_HEX < 0x070600
        BRepAlgoAPI_Common anOp(shape0, shape1);
#   if OCC_VERSION_HEX < 0x070500
        anOp.SetProgressIndicator(*pi);
        pi->NewScope(100, "Make intersection");
        pi->Show();
#   else
        Message_ProgressScope scope(pi->Start(), "Make intersection", 100);
        anOp.SetProgressIndicator(scope);
#   endif
#else
        BRepAlgoAPI_Common anOp(shape0, shape1, pi->Start());
#endif
        anOp.SetFuzzyValue(EWTOLERANCE);
        anOp.Build();
#if OCC_VERSION_HEX < 0x070500
        pi->EndScope();
#endif
        if (!anOp.IsDone())
            return TopoDS_Shape();

        result = anOp.Shape();//always a compound
    }
    if (isTrulyEmpty(result)) {
        return TopoDS_Shape();
    }
    return result;
}

//a compound with no content is not considered IsNull by OCC.  A more thorough check
//is required.
//https://dev.opencascade.org/content/compound-empty
bool DrawViewPart::isTrulyEmpty(TopoDS_Shape inShape)
{
    if (!inShape.IsNull() && TopoDS_Iterator(inShape).More()) {
        return false;
    }
    return true;
}

void DrawViewPart::resetReferenceVerts()
{
    //    Base::Console().Message("DVP::resetReferenceVerts() %s\n", getNameInDocument());
    if (m_geometryObject) {
        removeAllReferencesFromGeom();
        addReferencesToGeom();
    }
}

GeometryObjectPtr DrawViewPart::getGeometryObject(bool noException) const
{
    if (!noException && !m_geometryObject) {
        THROWM(Base::RuntimeError, "No geometry")
    }
    return m_geometryObject;
}

// debugging ----------------------------------------------------------------------------

void DrawViewPart::dumpVerts(std::string text)
{
    if (!m_geometryObject) {
        Base::Console().Message("no verts to dump yet\n");
        return;
    }
    std::vector<TechDraw::VertexPtr> gVerts = getVertexGeometry();
    Base::Console().Message("%s - dumping %d vertGeoms\n", text.c_str(), gVerts.size());
    for (auto& gv : gVerts) {
        gv->dump();
    }
}

void DrawViewPart::dumpCosVerts(std::string text)
{
    std::vector<TechDraw::CosmeticVertex*> cVerts = CosmeticVertexes.getValues();
    Base::Console().Message("%s - dumping %d CosmeticVertexes\n", text.c_str(), cVerts.size());
    for (auto& cv : cVerts) {
        cv->dump("a CV");
    }
}

void DrawViewPart::dumpCosEdges(std::string text)
{
    std::vector<TechDraw::CosmeticEdge*> cEdges = CosmeticEdges.getValues();
    Base::Console().Message("%s - dumping %d CosmeticEdge\n", text.c_str(), cEdges.size());
    for (auto& ce : cEdges) {
        ce->dump("a CE");
    }
}

PyObject* DrawViewPart::getPyObject()
{
    if (PythonObject.is(Py::_None())) {
        // ref counter is set to 1
        PythonObject = Py::Object(new DrawViewPartPy(this), true);
    }
    return Py::new_reference_to(PythonObject);
}

// Python Drawing feature ---------------------------------------------------------

namespace App
{
/// @cond DOXERR
PROPERTY_SOURCE_TEMPLATE(TechDraw::DrawViewPartPython, TechDraw::DrawViewPart)
template<> const char* TechDraw::DrawViewPartPython::getViewProviderName() const
{
    return "TechDrawGui::ViewProviderViewPart";
}
/// @endcond

// explicit template instantiation
template class TechDrawExport FeaturePythonT<TechDraw::DrawViewPart>;
}// namespace App
