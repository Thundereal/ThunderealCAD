/***************************************************************************
 *   Copyright (c) 2014 Luke Parry <l.parry@warwick.ac.uk>                 *
 *   Copyright (c) 2022 WandererFan <wandererfan@gmail.com>                *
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
#include <iomanip>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include <QApplication>
#include <QKeyEvent>
#include <QMessageBox>
#include <QMouseEvent>
#endif//#ifndef _PreComp_

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/Tools.h>
#include <Gui/Action.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/CommandT.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection.h>
#include <Gui/SelectionObject.h>
#include <Mod/TechDraw/App/DrawDimHelper.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/Geometry.h>
#include <Mod/TechDraw/App/LandmarkDimension.h>
#include <Mod/TechDraw/App/Preferences.h>
#include <Mod/TechDraw/App/TechDrawParams.h>

#include "CommandExtensionDims.h"
#include "DimensionValidators.h"
#include "DrawGuiUtil.h"
#include "MDIViewPage.h"
#include "QGIViewDimension.h"
#include "QGVPage.h"
#include "Rez.h"
#include "TaskDimRepair.h"
#include "TaskLinkDim.h"
#include "TaskSelectLineAttributes.h"
#include "TechDrawHandler.h"
#include "ViewProviderDimension.h"
#include "ViewProviderDrawingView.h"
#include "ViewProviderPage.h"


using namespace TechDrawGui;
using namespace TechDraw;
using namespace std;


//===========================================================================
// utility routines
//===========================================================================

//internal functions
bool _checkSelection(Gui::Command* cmd, unsigned maxObjs = 2);
bool _checkDrawViewPart(Gui::Command* cmd);

void execDistance(Gui::Command* cmd);
void execDistanceX(Gui::Command* cmd);
void execDistanceY(Gui::Command* cmd);
void execAngle(Gui::Command* cmd);
void execAngle3Pt(Gui::Command* cmd);
void execRadius(Gui::Command* cmd);
void execDiameter(Gui::Command* cmd);
void execArea(Gui::Command* cmd);

void execExtent(Gui::Command* cmd, int direction);

DrawViewDimension* dimensionMaker(TechDraw::DrawViewPart* dvp,
                                  std::string dimType,
                                  ReferenceVector references2d,
                                  ReferenceVector references3d,
                                  bool doPosition=true);

void positionDimText(DrawViewDimension* dim, int offsetIndex = 0);
DrawViewDimension* makeDimension(TechDraw::DrawViewPart* dvp,
                                 const std::string& dimType,
                                 const ReferenceVector& references2d,
                                 const ReferenceVector& references3d);

//===========================================================================
// TechDraw_Dimension
//===========================================================================

namespace
{
using DimType = TechDraw::DrawViewDimension::DimensionType;

//! what was picked, by kind (upstream 26.3's GeomSelectionSizes)
struct PickSizes
{
    size_t pts, lns, cir, ell, spl, fcs;

    bool only(size_t p, size_t l, size_t c, size_t e, size_t s, size_t f) const
    {
        return pts == p && lns == l && cir == c && ell == e && spl == s && fcs == f;
    }
    bool facesOnly() const
    {
        return fcs > 0 && pts + lns + cir + ell + spl == 0;
    }
};

bool sameRef(const ReferenceEntry& a, const ReferenceEntry& b)
{
    return a.getObject() == b.getObject() && a.getSubName() == b.getSubName();
}

QGIViewDimension* qgiOf(DrawViewDimension* dim)
{
    auto vp = dynamic_cast<ViewProviderDimension*>(Gui::Application::Instance->getViewProvider(dim));
    return vp ? dynamic_cast<QGIViewDimension*>(vp->getQView()) : nullptr;
}
}// namespace

/** The smart Dimension tool (upstream 26.3's TDHandlerDimension, register
 * 541, with upstream cd31d0e698's fix: the page owns the tool, and the
 * selection observer checks there is a page). The edges, vertexes and faces
 * clicked make the dimension that fits them, which follows the mouse until a
 * click on empty paper places it. M offers the other dimensions that fit;
 * moving off a slanted distance turns it horizontal or vertical.
 *
 * A click mode (docs/DragAbort.md sec 2): nothing is held down between its
 * clicks; Esc and the right button are its own. One step per dimension
 * placed: the transaction opens with the first preview, is aborted when the
 * preview is remade, cleared or the tool ends, and committed when it is
 * placed. While the tool waits for picks nothing is open.
 */
class TDHandlerDimension: public TechDrawHandler, public Gui::SelectionObserver
{
public:
    TDHandlerDimension(ReferenceVector refs, TechDraw::DrawViewPart* view)
        : SelectionObserver(true)
        , initialSelection(std::move(refs))
        , partFeat(view)
    {}
    ~TDHandlerDimension() override
    {
        // a tool deleted with a preview made: nothing of it stays
        abortOwn();
    }

    enum class Available
    {
        First,
        Second,
        Third,
        Fourth,
        Fifth,
        Reset
    };
    enum class Special
    {
        LineOr2PointsDistance,
        LineOr2PointsChamfer,
        ExtentDistance,
        ChainDistance,
        CoordDistance,
        None
    };

    void activated() override
    {
        if (viewPage) {
            viewPage->setDimensionsPickable(false);
        }
        Gui::Selection().setSelectionStyle(Gui::SelectionSingleton::SelectionStyle::GreedySelection);
        handleInitialSelection();
    }

    void deactivated() override
    {
        // ended: it hears of no selection from here (register 577) -- it is
        // deleted later, and its page may be gone by then
        detachSelection();
        Gui::Selection().setSelectionStyle(Gui::SelectionSingleton::SelectionStyle::NormalSelection);
        abortOwn();
        dims.clear();
    }

    void keyPressEvent(QKeyEvent* event) override
    {
        if (isNextToolModeKey(event)) {
            iterateToolMode();
            event->accept();
            return;
        }
        if (event->key() == Qt::Key_Z && (event->modifiers() & Qt::ControlModifier)) {
            // Ctrl+Z ends the tool, its preview gone: nothing of it to undo
            event->accept();
            quit();
            return;
        }
        TechDrawHandler::keyPressEvent(event);
    }

    //! picks made: the other dimensions they make, in turn
    bool canIterateToolMode() const override
    {
        return !selectionEmpty();
    }

    //! the next dimension the picks make (TechDraw_NextToolMode, M)
    void iterateToolMode() override
    {
        if (selectionEmpty()) {
            return;
        }
        switch (available) {
            case Available::First:
                available = Available::Second;
                break;
            case Available::Second:
                available = Available::Third;
                break;
            case Available::Third:
                available = Available::Fourth;
                break;
            case Available::Fourth:
                available = Available::Fifth;
                break;
            default:
                available = Available::First;
                break;
        }
        makeAppropriateDimension();
        followMouse();
    }

    //! Ctrl+Z ends the tool; the next-mode key and Esc as every page tool's
    bool takesKey(const QKeyEvent* event) const override
    {
        if (event->key() == Qt::Key_Z && event->modifiers() == Qt::ControlModifier) {
            return true;
        }
        return TechDrawHandler::takesKey(event);
    }

    void mouseMoveEvent(QMouseEvent* event) override
    {
        mousePos = event->pos();
        followMouse();
    }

    void mouseReleaseEvent(QMouseEvent* event) override
    {
        if (event->button() == Qt::RightButton) {
            event->accept();
            if (!dims.empty() || !selectionEmpty()) {
                // the right button clears what is picked; again, it ends the tool
                Gui::Selection().clearSelection();
                clearAndRestart();
                return;
            }
            quit();
            return;
        }
        if (event->button() != Qt::LeftButton) {
            return;
        }
        mousePos = event->pos();
        bool finalize = true;

        if (haveRemoved) {
            finalize = false;
            ReferenceVector& picks = pickVector(removedRef);
            picks.erase(std::remove_if(picks.begin(),
                                       picks.end(),
                                       [this](const ReferenceEntry& r) {
                                           return sameRef(r, removedRef);
                                       }),
                        picks.end());
            if (!selectionEmpty()) {
                available = Available::First;
                makeAppropriateDimension();
            }
            else {
                clearAndRestart();
            }
            haveRemoved = false;
        }

        if (haveAdded) {
            finalize = false;
            haveAdded = false;
            if (!addedRef.getSubName().empty()) {
                ReferenceVector& picks = pickVector(addedRef);
                picks.push_back(addedRef);
                if (DrawUtil::getGeomTypeFromName(addedRef.getSubName()) == "Face") {
                    // the area's leader ends where its face was clicked
                    QPointF p = toViewLocal(mousePos);
                    areaLeaderPoint = Base::Vector3d(Rez::appX(p.x()), Rez::appX(p.y()), 0.0);
                    hasAreaLeaderPoint = true;
                }
                available = Available::First;
                if (!makeAppropriateDimension()) {
                    // not a pick that makes a dimension: let go of it
                    blockRemoveSel = true;
                    Gui::Selection().rmvSelection(addedRef.getObject()->getDocument()->getName(),
                                                  addedRef.getObject()->getNameInDocument(),
                                                  addedRef.getSubName().c_str());
                    blockRemoveSel = false;
                    picks.erase(std::remove_if(picks.begin(),
                                               picks.end(),
                                               [this](const ReferenceEntry& r) {
                                                   return sameRef(r, addedRef);
                                               }),
                                picks.end());
                    if (&picks == &selFaces) {
                        // a face under the paper's click: the dimension is placed
                        finalize = true;
                    }
                }
            }
        }

        if (finalize && !dims.empty()) {
            finalizeCommand();// may end the tool: nothing of it after
            return;
        }
        followMouse();
    }

    void onSelectionChanged(const Gui::SelectionChanges& msg) override
    {
        if (msg.Type == Gui::SelectionChanges::ClrSelection || !isPageActive()) {
            // a selection made while another window is in front is that
            // window's: not taken, not refused (register 577)
            return;
        }
        auto reject = [&msg]() {
            if (msg.Type == Gui::SelectionChanges::AddSelection) {
                Gui::Selection().rmvSelection(msg.pDocName, msg.pObjectName, msg.pSubName);
            }
        };
        TechDraw::DrawPage* page = getPage();
        App::Document* pageDoc = page ? page->getDocument() : nullptr;
        if (!pageDoc || msg.Object.getObjectName().empty()
            || msg.Object.getDocument() != pageDoc) {
            reject();
            return;
        }
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(msg.Object.getObject());
        if (!dvp || (partFeat && partFeat != dvp)) {
            // dimensions are within one view
            reject();
            return;
        }
        partFeat = dvp;
        if (msg.Type == Gui::SelectionChanges::AddSelection) {
            addedRef = ReferenceEntry(dvp, msg.pSubName ? msg.pSubName : "");
            haveAdded = true;
        }
        else if (msg.Type == Gui::SelectionChanges::RmvSelection && !blockRemoveSel) {
            removedRef = ReferenceEntry(dvp, msg.pSubName ? msg.pSubName : "");
            haveRemoved = true;
        }
    }

private:
    QString getCrosshairCursorSVGName() const override
    {
        return QStringLiteral("TechDraw_Dimension_Pointer");
    }

    Special special = Special::None;
    Available available = Available::First;
    QPoint mousePos;
    ReferenceVector selPoints, selLine, selCircleArc, selEllipseArc, selSplineAndCo, selFaces,
        noVector;
    ReferenceEntry addedRef {nullptr, std::string()};
    ReferenceEntry removedRef {nullptr, std::string()};
    bool haveAdded = false;
    bool haveRemoved = false;
    ReferenceVector initialSelection;
    TechDraw::DrawViewPart* partFeat = nullptr;
    std::vector<DrawViewDimension*> dims;
    bool blockRemoveSel = false;
    Base::Vector3d areaLeaderPoint;
    bool hasAreaLeaderPoint = false;
    //! whether this tool's transaction is open, and its id
    bool open = false;
    int tid = 0;

    // -- transactions

    //! the preview is remade: what it was is taken back, a new step opens.
    //! Persistent: the step lives past the input that opened it, across the
    //! moves and picks to the placing click (docs/MultiViewEdit.md sec 12.2
    //! rule 5), and the tool ends it itself.
    void restartCommand(const char* name)
    {
        special = Special::None;
        abortOwn();
        tid = App::GetApplication().setActiveTransaction(name, /*persist*/ true);
        open = true;
        dims.clear();
    }

    //! whether this tool's step is the one open
    bool ownOpen() const
    {
        int current = 0;
        App::GetApplication().getActiveTransaction(&current);
        return open && tid != 0 && current == tid;
    }

    void abortOwn()
    {
        if (ownOpen()) {
            App::GetApplication().closeActiveTransaction(/*abort*/ true, tid);
        }
        open = false;
        tid = 0;
    }

    //! nothing picked, nothing previewed, nothing open
    void clearAndRestart()
    {
        abortOwn();
        special = Special::None;
        clearRefVectors();
        partFeat = nullptr;
        dims.clear();
        hasAreaLeaderPoint = false;
    }

    void finalizeCommand()
    {
        followMouse();
        for (auto dim : dims) {
            QGIViewDimension* qdim = qgiOf(dim);
            if (!qdim) {
                continue;
            }
            // both read before either is written: writing X redraws the
            // dimension, and the label with it at the Y still stored
            QGIDatumLabel* label = qdim->getDatumLabel();
            const double x = Rez::appX(label->X());
            const double y = -Rez::appX(label->Y());
            Gui::cmdAppObject(dim, std::ostringstream() << std::setprecision(12) << "X = " << x);
            Gui::cmdAppObject(dim, std::ostringstream() << std::setprecision(12) << "Y = " << y);
        }
        Gui::Command::updateActive();
        if (ownOpen()) {
            App::GetApplication().closeActiveTransaction(false, tid);
        }
        open = false;
        tid = 0;
        if (partFeat) {
            // the dimension under its view in the tree
            partFeat->touch(true);
        }
        dims.clear();
        if (TechDraw::TechDrawParams::getContinuousCreationMode()) {
            Gui::Selection().clearSelection();
            clearAndRestart();
        }
        else {
            quit();// the page lets go of this tool: nothing of it after
        }
    }

    // -- the preview and the mouse

    QPointF toViewLocal(QPoint pos) const
    {
        auto vpp = dynamic_cast<ViewProviderDrawingView*>(
            Gui::Application::Instance->getViewProvider(partFeat));
        if (!vpp || !vpp->getQView() || !viewPage) {
            return {};
        }
        return vpp->getQView()->mapFromScene(viewPage->mapToScene(pos));
    }

    //! the previews' labels where the mouse is, the distance's kind as the
    //! mouse says
    void followMouse()
    {
        if (dims.empty() || !partFeat) {
            return;
        }
        bool textToMiddle = false;
        Base::Vector3d dirMaster, delta;
        if (special == Special::LineOr2PointsDistance || special == Special::LineOr2PointsChamfer) {
            updateDistanceType();
        }
        else if (special == Special::ExtentDistance) {
            updateExtentDistanceType();
        }
        else if (special == Special::ChainDistance || special == Special::CoordDistance) {
            updateChainDistanceType();
            textToMiddle = true;
            pointPair pp = dims[0]->getLinearPoints();
            dirMaster = pp.second() - pp.first();
            if (QGIViewDimension* first = qgiOf(dims[0])) {
                QPointF firstPos = first->getDatumLabel()->pos();
                Base::Vector3d pMaster(firstPos.x(), firstPos.y(), 0.0);
                Base::Vector3d ipDelta =
                    DrawUtil::getTrianglePoint(pMaster, dirMaster, Base::Vector3d());
                delta = ipDelta.Normalize() * Rez::guiX(activeDimAttributes.getCascadeSpacing());
            }
        }
        if (dims.empty()) {
            return;
        }
        int i = 0;
        for (auto dim : dims) {
            auto type = static_cast<DimType>(dim->Type.getValue());
            moveDimension(dim, textToMiddle, dirMaster, delta, type, i);
            if (special == Special::CoordDistance) {
                i++;
            }
        }
    }

    void moveDimension(DrawViewDimension* dim,
                       bool textToMiddle,
                       Base::Vector3d dir,
                       Base::Vector3d delta,
                       DimType type,
                       int i)
    {
        QGIViewDimension* qdim = qgiOf(dim);
        if (!qdim) {
            return;
        }
        QGIDatumLabel* label = qdim->getDatumLabel();
        QPointF centre =
            labelCentreToBe(QPointF(label->X(), label->Y()), textToMiddle, dir, delta, type, i);
        qdim->setPickable(false);
        label->setPosFromCenter(centre.x(), centre.y());
        // X() and Y(), which the placing writes, follow only this
        label->setLabelCenter();
    }

    QPointF labelCentreToBe(QPointF curCentre,
                            bool textToMiddle,
                            Base::Vector3d dir,
                            Base::Vector3d delta,
                            DimType type,
                            int i)
    {
        QPointF scenePos = toViewLocal(mousePos);
        if (!textToMiddle) {
            return scenePos;
        }
        // a chain's or coordinates' labels: on their line, stepped apart
        double dimDistance = Rez::guiX(activeDimAttributes.getCascadeSpacing());
        if (type == DrawViewDimension::Distance) {
            Base::Vector3d pos3d(scenePos.x(), scenePos.y(), 0.0);
            Base::Vector3d pDim(curCentre.x(), curCentre.y(), 0.0);
            Base::Vector3d p3 = DrawUtil::getTrianglePoint(pos3d, dir, pDim) + delta * i;
            return {p3.x, p3.y};
        }
        pointPair pp = dims[0]->getLinearPoints();
        if (type == DrawViewDimension::DistanceX) {
            if (Rez::guiX(pp.first().y) > scenePos.y()) {
                dimDistance = -dimDistance;
            }
            return {curCentre.x(), scenePos.y() + i * dimDistance};
        }
        if (Rez::guiX(pp.first().x) > scenePos.x()) {
            dimDistance = -dimDistance;
        }
        return {scenePos.x() + i * dimDistance, curCentre.y()};
    }

    // -- the picks

    void handleInitialSelection()
    {
        if (initialSelection.empty()) {
            return;
        }
        available = Available::First;
        partFeat = dynamic_cast<TechDraw::DrawViewPart*>(initialSelection[0].getObject());
        if (!partFeat) {
            return;
        }
        for (auto& ref : initialSelection) {
            pickVector(ref).push_back(ref);
        }
        if (!makeAppropriateDimension()) {
            clearRefVectors();
        }
    }

    TechDraw::GeomType edgeType(const ReferenceEntry& ref) const
    {
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(ref.getObject());
        TechDraw::BaseGeomPtr geom =
            dvp ? dvp->getGeomByIndex(DrawUtil::getIndexFromName(ref.getSubName())) : nullptr;
        return geom ? geom->getGeomType() : TechDraw::NOTDEF;
    }

    ReferenceVector& pickVector(const ReferenceEntry& ref)
    {
        const std::string subName = ref.getSubName();
        if (subName.empty()) {
            return noVector;
        }
        const std::string geomName = DrawUtil::getGeomTypeFromName(subName);
        if (geomName == "Face") {
            return selFaces;
        }
        if (geomName == "Vertex") {
            return selPoints;
        }
        if (geomName != "Edge") {
            return noVector;
        }
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(ref.getObject());
        TechDraw::BaseGeomPtr geom =
            dvp ? dvp->getGeomByIndex(DrawUtil::getIndexFromName(subName)) : nullptr;
        if (!geom) {
            return noVector;
        }
        switch (geom->getGeomType()) {
            case TechDraw::GENERIC: {
                auto gen = std::static_pointer_cast<TechDraw::Generic>(geom);
                return gen->points.size() < 2 ? noVector : selLine;
            }
            case TechDraw::CIRCLE:
            case TechDraw::ARCOFCIRCLE:
                return selCircleArc;
            case TechDraw::ELLIPSE:
            case TechDraw::ARCOFELLIPSE:
                return selEllipseArc;
            case TechDraw::BSPLINE:
                return selSplineAndCo;
            default:
                return noVector;
        }
    }

    bool selectionEmpty() const
    {
        return selPoints.empty() && selLine.empty() && selCircleArc.empty()
            && selEllipseArc.empty() && selSplineAndCo.empty() && selFaces.empty();
    }

    ReferenceVector allRefs() const
    {
        ReferenceVector result;
        for (const ReferenceVector* v :
             {&selPoints, &selLine, &selCircleArc, &selEllipseArc, &selSplineAndCo, &selFaces}) {
            result.insert(result.end(), v->begin(), v->end());
        }
        return result;
    }

    void clearRefVectors()
    {
        for (ReferenceVector* v :
             {&selPoints, &selLine, &selCircleArc, &selEllipseArc, &selSplineAndCo, &selFaces}) {
            v->clear();
        }
    }

    //! the dimension the picks make; false where they make none
    bool makeAppropriateDimension()
    {
        bool selAllowed = false;
        const PickSizes s {selPoints.size(),
                           selLine.size(),
                           selCircleArc.size(),
                           selEllipseArc.size(),
                           selSplineAndCo.size(),
                           selFaces.size()};
        // a face only makes an area: with anything else picked, a face under
        // the placing click is not a pick (upstream's hasFacesOnly())
        if (s.facesOnly()) {
            if (s.fcs > 1) {
                Base::Console().Warning("Several faces are picked: the first is measured.\n");
            }
            makeCts_Faces(selAllowed);
        }
        else if (s.pts > 0) {
            if (s.only(1, 0, 0, 0, 0, 0)) {
                selAllowed = true;
            }
            else if (s.only(2, 0, 0, 0, 0, 0)) {
                makeCts_2Point(selAllowed);
            }
            else if (s.only(3, 0, 0, 0, 0, 0)) {
                makeCts_3Point(selAllowed);
            }
            else if (s.pts >= 4 && s.lns + s.cir + s.ell + s.spl + s.fcs == 0) {
                makeCts_4MorePoints(selAllowed);
            }
            else if (s.only(1, 1, 0, 0, 0, 0)) {
                makeCts_1Point1Line(selAllowed);
            }
            else if (s.only(1, 0, 1, 0, 0, 0)) {
                makeCts_1Point1Curve(selAllowed, selCircleArc);
            }
            else if (s.only(1, 0, 0, 1, 0, 0)) {
                makeCts_1Point1Curve(selAllowed, selEllipseArc);
            }
        }
        else if (s.lns > 0) {
            if (s.only(0, 1, 0, 0, 0, 0)) {
                makeCts_1Line(selAllowed);
            }
            else if (s.only(0, 2, 0, 0, 0, 0)) {
                makeCts_2Line(selAllowed);
            }
            else if (s.only(0, 1, 1, 0, 0, 0)) {
                makeCts_1Line1Curve(
                    selAllowed,
                    selCircleArc,
                    QT_TRANSLATE_NOOP("Command", "Add circle to line distance dimension"));
            }
            else if (s.only(0, 1, 0, 1, 0, 0)) {
                makeCts_1Line1Curve(
                    selAllowed,
                    selEllipseArc,
                    QT_TRANSLATE_NOOP("Command", "Add ellipse to line distance dimension"));
            }
        }
        else if (s.cir > 0) {
            if (s.only(0, 0, 1, 0, 0, 0)) {
                makeCts_1Curve(selAllowed, selCircleArc[0], TechDraw::ARCOFCIRCLE);
            }
            else if (s.only(0, 0, 2, 0, 0, 0)) {
                makeCts_2Curves(
                    selAllowed,
                    selCircleArc,
                    QT_TRANSLATE_NOOP("Command", "Add circle to circle distance dimension"));
            }
        }
        else if (s.ell > 0) {
            if (s.only(0, 0, 0, 1, 0, 0)) {
                makeCts_1Curve(selAllowed, selEllipseArc[0], TechDraw::ARCOFELLIPSE);
            }
            else if (s.only(0, 0, 0, 2, 0, 0)) {
                makeCts_2Curves(
                    selAllowed,
                    selEllipseArc,
                    QT_TRANSLATE_NOOP("Command", "Add ellipse to ellipse distance dimension"));
            }
        }
        else if (s.spl > 0) {
            if (s.only(0, 0, 0, 0, 1, 0)) {
                makeCts_1Spline(selAllowed);
            }
            else if (s.fcs == 0) {
                makeCts_1SplineAndMore(selAllowed);
            }
        }
        return selAllowed;
    }

    void makeCts_Faces(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add area dimension"));
            createAreaDimension(selFaces[0]);
            selAllowed = true;
            available = Available::Reset;
        }
    }

    void makeCts_2Point(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distance dimension"));
            createDistanceDimension("Distance", {selPoints[0], selPoints[1]});
            special = Special::LineOr2PointsDistance;
            selAllowed = true;
            if (!isDiagonal({selPoints[0], selPoints[1]})) {
                available = Available::Reset;
            }
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distanceX chamfer dimension"));
            createDistanceDimension("DistanceX", {selPoints[0], selPoints[1]}, true);
            special = Special::LineOr2PointsChamfer;
            available = Available::Reset;
        }
    }

    void makeCts_3Point(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add horizontal chain dimensions"));
            createChainDimension("DistanceX");
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add horizontal coordinate dimensions"));
            createCoordDimension("DistanceX");
        }
        if (available == Available::Third) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add 3-points angle dimension"));
            create3pAngleDimension({selPoints[0], selPoints[1], selPoints[2]});
        }
        else if (available == Available::Fourth) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add 3-points angle dimension"));
            create3pAngleDimension({selPoints[1], selPoints[2], selPoints[0]});
        }
        else if (available == Available::Fifth) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add 3-points angle dimension"));
            create3pAngleDimension({selPoints[2], selPoints[0], selPoints[1]});
            available = Available::Reset;
        }
    }

    void makeCts_4MorePoints(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add horizontal chain dimensions"));
            createChainDimension("DistanceX");
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add horizontal coordinate dimensions"));
            createCoordDimension("DistanceX");
            available = Available::Reset;
        }
    }

    void makeCts_1Point1Line(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add point to line distance dimension"));
            createDistanceDimension("Distance", {selPoints[0], selLine[0]});
            selAllowed = true;
            available = Available::Reset;
        }
    }

    void makeCts_1Point1Curve(bool& selAllowed, const ReferenceVector& curves)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add length dimension"));
            createDistanceDimension("Distance", {selPoints[0], curves[0]});
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add extent dimension"));
            createExtentDistanceDimension("DistanceX");
            available = Available::Reset;
        }
    }

    void makeCts_1Line(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add length dimension"));
            createDistanceDimension("Distance", {selLine[0]});
            special = Special::LineOr2PointsDistance;
            selAllowed = true;
            if (!isDiagonal({selLine[0]})) {
                available = Available::Reset;
            }
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distanceX chamfer dimension"));
            createDistanceDimension("DistanceX", {selLine[0]}, true);
            special = Special::LineOr2PointsChamfer;
            available = Available::Reset;
        }
    }

    void makeCts_2Line(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add angle dimension"));
            createAngleDimension(selLine[0], selLine[1]);
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add extent dimension"));
            createExtentDistanceDimension("DistanceX");
            available = Available::Reset;
        }
    }

    void makeCts_1Line1Curve(bool& selAllowed, const ReferenceVector& curves, const char* name)
    {
        if (available == Available::First) {
            restartCommand(name);
            createDistanceDimension("Distance", {curves[0], selLine[0]});
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add extent dimension"));
            createExtentDistanceDimension("DistanceX");
            available = Available::Reset;
        }
    }

    //! a circle or an ellipse, or an arc of one: \a arcType the arc's type
    void makeCts_1Curve(bool& selAllowed, ReferenceEntry ref, TechDraw::GeomType arcType)
    {
        if (available == Available::First) {
            createRadiusDiameterDimension(ref, true);
            selAllowed = true;
        }
        if (available == Available::Second) {
            createRadiusDiameterDimension(ref, false);
            if (edgeType(ref) != arcType) {
                available = Available::Reset;
            }
        }
        if (available == Available::Third) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add arc length dimension"));
            createArcLengthDimension(ref);
            available = Available::Reset;
        }
    }

    void makeCts_2Curves(bool& selAllowed, const ReferenceVector& curves, const char* name)
    {
        if (available == Available::First) {
            restartCommand(name);
            createDistanceDimension("Distance", {curves[0], curves[1]});
            selAllowed = true;
        }
        if (available == Available::Second) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add extent dimension"));
            createExtentDistanceDimension("DistanceX");
            available = Available::Reset;
        }
    }

    void makeCts_1Spline(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add edge length dimension"));
            createArcLengthDimension(selSplineAndCo[0]);
            selAllowed = true;
            available = Available::Reset;
        }
    }

    void makeCts_1SplineAndMore(bool& selAllowed)
    {
        if (available == Available::First) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add extent dimension"));
            createExtentDistanceDimension("DistanceX");
            selAllowed = true;
            available = Available::Reset;
        }
    }

    // -- the dimensions

    void added(DrawViewDimension* dim)
    {
        if (!dim) {
            return;
        }
        dims.push_back(dim);
        if (QGIViewDimension* qdim = qgiOf(dim)) {
            qdim->setPickable(false);
        }
    }

    void createAreaDimension(const ReferenceEntry& ref)
    {
        DrawViewDimension* dim = makeDimension(partFeat, "Area", {ref}, {});
        if (hasAreaLeaderPoint) {
            // the leader ends where the face was clicked
            dim->UseAreaLeaderPoint.setValue(true);
            dim->AreaLeaderPoint.setValue(areaLeaderPoint);
            dim->recomputeFeature();
            hasAreaLeaderPoint = false;
        }
        added(dim);
    }

    void createRadiusDiameterDimension(const ReferenceEntry& ref, bool firstCstr)
    {
        const TechDraw::GeomType type = edgeType(ref);
        const bool isCircle = type == TechDraw::CIRCLE || type == TechDraw::ELLIPSE;
        const bool diameter = TechDraw::TechDrawParams::getDimensioningDiameter();
        const bool radius = TechDraw::TechDrawParams::getDimensioningRadius();
        if ((firstCstr && radius && !diameter) || (!firstCstr && !radius && diameter)
            || (firstCstr && radius && diameter && !isCircle)
            || (!firstCstr && radius && diameter && isCircle)) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add radius dimension"));
            added(makeDimension(partFeat, "Radius", {ref}, {}));
        }
        else {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add diameter dimension"));
            added(makeDimension(partFeat, "Diameter", {ref}, {}));
        }
    }

    void createAngleDimension(const ReferenceEntry& ref1, const ReferenceEntry& ref2)
    {
        if (TechDraw::isValidMultiEdge({ref1, ref2}) != TechDraw::isAngle) {
            // parallel: their distance
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distance dimension"));
            createDistanceDimension("Distance", {ref1, ref2});
            return;
        }
        added(makeDimension(partFeat, "Angle", {ref1, ref2}, {}));
    }

    void create3pAngleDimension(const ReferenceVector& refs)
    {
        added(makeDimension(partFeat, "Angle3Pt", refs, {}));
    }

    void createArcLengthDimension(const ReferenceEntry& ref)
    {
        added(makeArcLengthDimension(ref));
    }

    void createDistanceDimension(const std::string& type,
                                 const ReferenceVector& refs,
                                 bool chamfer = false)
    {
        DrawViewDimension* dim = makeDimension(partFeat, type, refs, {});
        if (chamfer) {
            // the chamfer's angle after the value
            TechDraw::pointPair pp = dim->getLinearPoints();
            double dx = pp.first().x - pp.second().x;
            double dy = pp.first().y - pp.second().y;
            int alpha = int(std::round(
                Base::toDegrees(std::abs(std::atan(type == "DistanceY" ? (dx / dy) : (dy / dx))))));
            // " x<alpha>" and a degree sign, U+00B0
            dim->FormatSpec.setValue(std::string(dim->FormatSpec.getValue()) + " x"
                                     + std::to_string(alpha) + "\xc2\xb0");
        }
        added(dim);
    }

    void createExtentDistanceDimension(const std::string& type)
    {
        special = Special::ExtentDistance;
        std::vector<std::string> names;
        for (auto& ref : allRefs()) {
            names.push_back(ref.getSubName());
        }
        added(DrawDimHelper::makeExtentDim(partFeat, names, type == "DistanceY" ? 1 : 0));
    }

    //! a distance's kind as the mouse is placed: above or below it horizontal,
    //! beside it vertical, off a corner aligned
    void updateDistanceType()
    {
        auto type = static_cast<DimType>(dims[0]->Type.getValue());
        const Special backup = special;
        const bool chamfer = special == Special::LineOr2PointsChamfer;
        TechDraw::pointPair pp = dims[0]->getLinearPoints();
        Base::Vector3d pnt1 = Rez::guiX(pp.first());
        Base::Vector3d pnt2 = Rez::guiX(pp.second());
        QPointF fpos = toViewLocal(mousePos);
        double minX = std::min(pnt1.x, pnt2.x), maxX = std::max(pnt1.x, pnt2.x);
        double minY = std::min(pnt1.y, pnt2.y), maxY = std::max(pnt1.y, pnt2.y);

        std::string newType = "Distance";
        if (fpos.x() > minX && fpos.x() < maxX && (fpos.y() < minY || fpos.y() > maxY)
            && type != DrawViewDimension::DistanceX) {
            restartCommand(chamfer ? QT_TRANSLATE_NOOP("Command", "Add distanceX chamfer dimension")
                                   : QT_TRANSLATE_NOOP("Command", "Add distanceX dimension"));
            newType = "DistanceX";
        }
        else if (fpos.y() > minY && fpos.y() < maxY && (fpos.x() < minX || fpos.x() > maxX)
                 && type != DrawViewDimension::DistanceY) {
            restartCommand(chamfer ? QT_TRANSLATE_NOOP("Command", "Add distanceY chamfer dimension")
                                   : QT_TRANSLATE_NOOP("Command", "Add distanceY dimension"));
            newType = "DistanceY";
        }
        else if ((((fpos.y() < minY || fpos.y() > maxY) && (fpos.x() < minX || fpos.x() > maxX))
                  || (fpos.y() > minY && fpos.y() < maxY && fpos.x() > minX && fpos.x() < maxX))
                 && type != DrawViewDimension::Distance && !chamfer) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distance dimension"));
        }
        else {
            return;
        }
        special = backup;
        if (selLine.size() == 1) {
            createDistanceDimension(newType, {selLine[0]}, chamfer);
        }
        else {
            createDistanceDimension(newType, {selPoints[0], selPoints[1]}, chamfer);
        }
    }

    void updateExtentDistanceType()
    {
        auto type = static_cast<DimType>(dims[0]->Type.getValue());
        TechDraw::pointPair pp = dims[0]->getLinearPoints();
        Base::Vector3d pnt1 = Rez::guiX(pp.first());
        Base::Vector3d pnt2 = Rez::guiX(pp.second());
        QPointF fpos = toViewLocal(mousePos);
        double minX = std::min(pnt1.x, pnt2.x), maxX = std::max(pnt1.x, pnt2.x);
        double minY = std::min(pnt1.y, pnt2.y), maxY = std::max(pnt1.y, pnt2.y);
        if (fpos.x() > minX && fpos.x() < maxX && (fpos.y() < minY || fpos.y() > maxY)
            && type != DrawViewDimension::DistanceX) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distanceX extent dimension"));
            createExtentDistanceDimension("DistanceX");
        }
        else if (fpos.y() > minY && fpos.y() < maxY && (fpos.x() < minX || fpos.x() > maxX)
                 && type != DrawViewDimension::DistanceY) {
            restartCommand(QT_TRANSLATE_NOOP("Command", "Add distanceY extent dimension"));
            createExtentDistanceDimension("DistanceY");
        }
    }

    void updateChainDistanceType()
    {
        double minX = std::numeric_limits<double>::max();
        double minY = std::numeric_limits<double>::max();
        double maxX = -std::numeric_limits<double>::max();
        double maxY = -std::numeric_limits<double>::max();
        for (auto dim : dims) {
            TechDraw::pointPair pp = dim->getLinearPoints();
            Base::Vector3d pnt1 = Rez::guiX(pp.first());
            Base::Vector3d pnt2 = Rez::guiX(pp.second());
            minX = std::min(minX, std::min(pnt1.x, pnt2.x));
            maxX = std::max(maxX, std::max(pnt1.x, pnt2.x));
            minY = std::min(minY, std::min(pnt1.y, pnt2.y));
            maxY = std::max(maxY, std::max(pnt1.y, pnt2.y));
        }
        QPointF fpos = toViewLocal(mousePos);
        auto type = static_cast<DimType>(dims[0]->Type.getValue());
        const bool chain = special == Special::ChainDistance;
        if (fpos.x() > minX && fpos.x() < maxX && (fpos.y() < minY || fpos.y() > maxY)
            && type != DrawViewDimension::DistanceX) {
            restartCommand(chain ? QT_TRANSLATE_NOOP("Command", "Add horizontal chain dimensions")
                                 : QT_TRANSLATE_NOOP("Command", "Add horizontal coordinate dimensions"));
            chain ? createChainDimension("DistanceX") : createCoordDimension("DistanceX");
        }
        else if (fpos.y() > minY && fpos.y() < maxY && (fpos.x() < minX || fpos.x() > maxX)
                 && type != DrawViewDimension::DistanceY) {
            restartCommand(chain ? QT_TRANSLATE_NOOP("Command", "Add vertical chain dimensions")
                                 : QT_TRANSLATE_NOOP("Command", "Add vertical coordinate dimensions"));
            chain ? createChainDimension("DistanceY") : createCoordDimension("DistanceY");
        }
        else if ((fpos.y() < minY || fpos.y() > maxY) && (fpos.x() < minX || fpos.x() > maxX)
                 && type != DrawViewDimension::Distance) {
            restartCommand(chain ? QT_TRANSLATE_NOOP("Command", "Add oblique chain dimensions")
                                 : QT_TRANSLATE_NOOP("Command", "Add oblique coordinate dimensions"));
            chain ? createChainDimension("Distance") : createCoordDimension("Distance");
        }
    }

    void createChainDimension(const std::string& type)
    {
        special = Special::ChainDistance;
        if (type == "Distance") {
            for (auto dim : makeObliqueChainDimension(selPoints)) {
                added(dim);
            }
            return;
        }
        for (size_t i = 0; i + 1 < selPoints.size(); ++i) {
            DrawViewDimension* dim =
                makeDimension(partFeat, type, {selPoints[i], selPoints[i + 1]}, {});
            positionDimText(dim);
            added(dim);
        }
    }

    void createCoordDimension(const std::string& type)
    {
        special = Special::CoordDistance;
        if (type == "Distance") {
            for (auto dim : makeObliqueCoordDimension(selPoints)) {
                added(dim);
            }
            return;
        }
        for (size_t i = 0; i + 1 < selPoints.size(); ++i) {
            DrawViewDimension* dim =
                makeDimension(partFeat, type, {selPoints[0], selPoints[i + 1]}, {});
            positionDimText(dim, int(i));
            added(dim);
        }
    }

    //! not horizontal, not vertical: a distance that may turn either
    bool isDiagonal(const ReferenceVector& refs)
    {
        return TechDraw::validateDimSelection(refs, {"Edge", "Vertex"}, {1, 2}, {TechDraw::isDiagonal})
            == TechDraw::isDiagonal;
    }
};

DEF_STD_CMD_A(CmdTechDrawNextToolMode)

/** The running page tool's next mode: for the Dimension tool, the next
 * dimension its picks make. A command, so its key (M) is rebound in
 * Customize > Keyboard as any other -- the Sketcher's Next Tool Mode is the
 * same -- and the tool takes that key itself while the page has the focus.
 */
CmdTechDrawNextToolMode::CmdTechDrawNextToolMode()
    : Command("TechDraw_NextToolMode")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Next Tool Mode");
    sToolTipText = QT_TR_NOOP(
        "While Insert Dimension runs with something picked: the next dimension the picks\n"
        "make -- a circle's radius after its diameter, an angle after a chain.");
    sWhatsThis = "TechDraw_NextToolMode";
    sStatusTip = sToolTipText;
    sAccel = "M";
}

namespace
{
TechDrawHandler* activePageTool()
{
    auto mdi = qobject_cast<MDIViewPage*>(Gui::getMainWindow()->activeWindow());
    ViewProviderPage* vpp = mdi ? mdi->getViewProviderPage() : nullptr;
    QGVPage* page = vpp ? vpp->getQGVPage() : nullptr;
    return page ? page->toolHandler() : nullptr;
}
}// namespace

void CmdTechDrawNextToolMode::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    if (TechDrawHandler* tool = activePageTool()) {
        if (tool->canIterateToolMode()) {
            tool->iterateToolMode();
        }
    }
}

bool CmdTechDrawNextToolMode::isActive()
{
    TechDrawHandler* tool = activePageTool();
    return tool && tool->canIterateToolMode();
}

DEF_STD_CMD_A(CmdTechDrawDimension)

CmdTechDrawDimension::CmdTechDrawDimension()
    : Command("TechDraw_Dimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Dimension");
    sToolTipText = QT_TR_NOOP(
        "Inserts the dimension that fits what you pick: click edges, vertexes or a face.\n"
        "Where several fit, Next Tool Mode (M by default) offers the others. A click on\n"
        "empty paper places it; the right button clears the picks, and Esc ends the tool.");
    sWhatsThis = "TechDraw_Dimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_Dimension";
    sAccel = "D";
}

void CmdTechDrawDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    if (Gui::Control().activeDialog()) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }
    auto mdi = qobject_cast<MDIViewPage*>(Gui::getMainWindow()->activeWindow());
    ViewProviderPage* vpp = mdi ? mdi->getViewProviderPage() : nullptr;
    QGVPage* page = vpp ? vpp->getQGVPage() : nullptr;
    if (!page) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("No page"),
                             QObject::tr("Open the page to dimension in its window first."));
        return;
    }
    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);
    // owned by the page from here (upstream cd31d0e698)
    page->activateHandler(new TDHandlerDimension(references2d, partFeat));
}

bool CmdTechDrawDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

//===========================================================================
// TechDraw_CompDimensionTools
//===========================================================================

/** One toolbar button holding the dimension tools, as the Sketcher's
 * Dimension group does (register 596, upstream 26.3's group): Insert
 * Dimension first, the one shown until another is picked from the list,
 * then the kinds it makes, the extents, and the chain, coordinate and
 * chamfer tools. The button shows the last one picked.
 */
class CmdTechDrawCompDimensionTools: public Gui::GroupCommand
{
public:
    CmdTechDrawCompDimensionTools()
        : GroupCommand("TechDraw_CompDimensionTools")
    {
        sAppModule = "TechDraw";
        sGroup = "TechDraw";
        sMenuText = QT_TR_NOOP("Dimension");
        sToolTipText = QT_TR_NOOP("Dimension tools");
        sWhatsThis = "TechDraw_CompDimensionTools";
        sStatusTip = sToolTipText;

        setCheckable(false);

        addCommand("TechDraw_Dimension");
        addCommand();// separator
        addCommand("TechDraw_LengthDimension");
        addCommand("TechDraw_HorizontalDimension");
        addCommand("TechDraw_VerticalDimension");
        addCommand("TechDraw_RadiusDimension");
        addCommand("TechDraw_DiameterDimension");
        addCommand("TechDraw_AngleDimension");
        addCommand("TechDraw_3PtAngleDimension");
        addCommand("TechDraw_AreaDimension");
        addCommand("TechDraw_ExtensionCreateLengthArc");
        addCommand();// separator
        addCommand("TechDraw_HorizontalExtentDimension");
        addCommand("TechDraw_VerticalExtentDimension");
        addCommand();// separator
        addCommand("TechDraw_ExtensionCreateHorizChainDimension");
        addCommand("TechDraw_ExtensionCreateVertChainDimension");
        addCommand("TechDraw_ExtensionCreateObliqueChainDimension");
        addCommand();// separator
        addCommand("TechDraw_ExtensionCreateHorizCoordDimension");
        addCommand("TechDraw_ExtensionCreateVertCoordDimension");
        addCommand("TechDraw_ExtensionCreateObliqueCoordDimension");
        addCommand();// separator
        addCommand("TechDraw_ExtensionCreateHorizChamferDimension");
        addCommand("TechDraw_ExtensionCreateVertChamferDimension");
    }

    const char* className() const override
    {
        return "CmdTechDrawCompDimensionTools";
    }

    bool isActive() override
    {
        // the group's own: the button takes the icon of the tool it shows as
        // that tool can run now -- without it, a button made before any page
        // was open kept that tool's greyed icon after one opened
        Gui::GroupCommand::isActive();
        return DrawGuiUtil::needPage(this) && DrawGuiUtil::needView(this);
    }
};

//===========================================================================
// TechDraw_RadiusDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawRadiusDimension)

CmdTechDrawRadiusDimension::CmdTechDrawRadiusDimension()
    : Command("TechDraw_RadiusDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Radius Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_RadiusDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_RadiusDimension";
}

void CmdTechDrawRadiusDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execRadius(this);
}

bool CmdTechDrawRadiusDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execRadius(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a radius dimension
    StringVector acceptableGeometry({"Edge"});
    std::vector<int> minimumCounts({1});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys(
        {isCircle, isEllipse, isBSplineCircle});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d radius dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d(isInvalid);
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d radius dimension from selection"));
            return;
        }
    }

    //errors and warnings
    if (geometryRefs2d == isEllipse || geometryRefs3d == isEllipse) {
        QMessageBox::StandardButton result = QMessageBox::warning(
            Gui::getMainWindow(),
            QObject::tr("Ellipse Curve Warning"),
            QObject::tr("Selected edge is an Ellipse.  Radius will be approximate. Continue?"),
            QMessageBox::Ok | QMessageBox::Cancel,
            QMessageBox::Cancel);
        if (result != QMessageBox::Ok) {
            return;
        }
    }
    if (geometryRefs2d == isBSplineCircle || geometryRefs3d == isBSplineCircle) {
        QMessageBox::StandardButton result = QMessageBox::warning(
            Gui::getMainWindow(),
            QObject::tr("BSpline Curve Warning"),
            QObject::tr("Selected edge is a BSpline.  Radius will be approximate. Continue?"),
            QMessageBox::Ok | QMessageBox::Cancel,
            QMessageBox::Cancel);
        if (result != QMessageBox::Ok) {
            return;
        }
    }
    if (geometryRefs2d == isBSpline || geometryRefs3d == isBSpline) {
        QMessageBox::critical(
            Gui::getMainWindow(),
            QObject::tr("BSpline Curve Error"),
            QObject::tr("Selected edge is a BSpline and a radius can not be calculated."));
        return;
    }

    //build the dimension
    //    DrawViewDimension* dim =
    dimensionMaker(partFeat, "Radius", references2d, references3d, false);
}


//===========================================================================
// TechDraw_DiameterDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawDiameterDimension)

CmdTechDrawDiameterDimension::CmdTechDrawDiameterDimension()
    : Command("TechDraw_DiameterDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Diameter Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_DiameterDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_DiameterDimension";
}

void CmdTechDrawDiameterDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execDiameter(this);
}

bool CmdTechDrawDiameterDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execDiameter(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a diameter dimension
    StringVector acceptableGeometry({"Edge"});
    std::vector<int> minimumCounts({1});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys(
        {isCircle, isEllipse, isBSplineCircle});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d diameter dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d(isInvalid);
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d diameter dimension from selection"));
            return;
        }
    }

    //errors and warnings
    if (geometryRefs2d == isEllipse || geometryRefs3d == isEllipse) {
        QMessageBox::StandardButton result = QMessageBox::warning(
            Gui::getMainWindow(),
            QObject::tr("Ellipse Curve Warning"),
            QObject::tr("Selected edge is an Ellipse.  Diameter will be approximate. Continue?"),
            QMessageBox::Ok | QMessageBox::Cancel,
            QMessageBox::Cancel);
        if (result != QMessageBox::Ok) {
            return;
        }
    }
    if (geometryRefs2d == isBSplineCircle || geometryRefs3d == isBSplineCircle) {
        QMessageBox::StandardButton result = QMessageBox::warning(
            Gui::getMainWindow(),
            QObject::tr("BSpline Curve Warning"),
            QObject::tr("Selected edge is a BSpline.  Diameter will be approximate. Continue?"),
            QMessageBox::Ok | QMessageBox::Cancel,
            QMessageBox::Cancel);
        if (result != QMessageBox::Ok) {
            return;
        }
    }
    if (geometryRefs2d == isBSpline || geometryRefs3d == isBSpline) {
        QMessageBox::critical(
            Gui::getMainWindow(),
            QObject::tr("BSpline Curve Error"),
            QObject::tr("Selected edge is a BSpline and a diameter can not be calculated."));
        return;
    }

    //build the dimension
    //    DrawViewDimension* dim =
    dimensionMaker(partFeat, "Diameter", references2d, references3d, false);

}

//===========================================================================
// TechDraw_LengthDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawLengthDimension)

CmdTechDrawLengthDimension::CmdTechDrawLengthDimension()
    : Command("TechDraw_LengthDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Length Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_LengthDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_LengthDimension";
}

void CmdTechDrawLengthDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execDistance(this);
}

bool CmdTechDrawLengthDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execDistance(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a length dimension
    StringVector acceptableGeometry({"Edge", "Vertex"});
    std::vector<int> minimumCounts({1, 2});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys(
        {isVertical, isHorizontal, isDiagonal, isHybrid});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);

    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d linear dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);

        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d linear dimension from selection"));
            return;
        }
    }

    //build the dimension
    dimensionMaker(partFeat, "Distance", references2d, references3d);
}

//===========================================================================
// TechDraw_HorizontalDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawHorizontalDimension)

CmdTechDrawHorizontalDimension::CmdTechDrawHorizontalDimension()
    : Command("TechDraw_HorizontalDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Horizontal Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_HorizontalDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_HorizontalDimension";
    sAccel = "SHIFT+H";
}

void CmdTechDrawHorizontalDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execDistanceX(this);
}

bool CmdTechDrawHorizontalDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execDistanceX(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a length dimension
    StringVector acceptableGeometry({"Edge", "Vertex"});
    std::vector<int> minimumCounts({1, 2});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys({isHorizontal, isDiagonal, isHybrid});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d horizontal dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(
                Gui::getMainWindow(),
                QObject::tr("Incorrect Selection"),
                QObject::tr("Can not make 3d horizontal dimension from selection"));
            return;
        }
    }

    //build the dimension
    dimensionMaker(partFeat, "DistanceX", references2d, references3d);
}

//===========================================================================
// TechDraw_VerticalDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawVerticalDimension)

CmdTechDrawVerticalDimension::CmdTechDrawVerticalDimension()
    : Command("TechDraw_VerticalDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Vertical Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_VerticalDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_VerticalDimension";
    sAccel = "SHIFT+V";
}

void CmdTechDrawVerticalDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execDistanceY(this);
}

bool CmdTechDrawVerticalDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execDistanceY(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a length dimension
    StringVector acceptableGeometry({"Edge", "Vertex"});
    std::vector<int> minimumCounts({1, 2});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys({isVertical, isDiagonal, isHybrid});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d vertical dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isVertical) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d vertical dimension from selection"));
            return;
        }
    }

    //build the dimension
    dimensionMaker(partFeat, "DistanceY", references2d, references3d);
}

//===========================================================================
// TechDraw_AngleDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawAngleDimension)

CmdTechDrawAngleDimension::CmdTechDrawAngleDimension()
    : Command("TechDraw_AngleDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Angle Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_AngleDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_AngleDimension";
}

void CmdTechDrawAngleDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execAngle(this);
}

bool CmdTechDrawAngleDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execAngle(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a length dimension
    StringVector acceptableGeometry({"Edge"});
    std::vector<int> minimumCounts({2});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys({isAngle});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d angle dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d angle dimension from selection"));
            return;
        }
    }

    //build the dimension
    dimensionMaker(partFeat, "Angle", references2d, references3d);
}

//===========================================================================
// TechDraw_3PtAngleDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDraw3PtAngleDimension)

CmdTechDraw3PtAngleDimension::CmdTechDraw3PtAngleDimension()
    : Command("TechDraw_3PtAngleDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert 3-Point Angle Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_3PtAngleDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_3PtAngleDimension";
}

void CmdTechDraw3PtAngleDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execAngle3Pt(this);
}

bool CmdTechDraw3PtAngleDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

void execAngle3Pt(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a length dimension
    StringVector acceptableGeometry({"Vertex"});
    std::vector<int> minimumCounts({3});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys({isAngle3Pt});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d angle dimension from selection"));
        return;
    }

    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == TechDraw::isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d angle dimension from selection"));
            return;
        }
    }

    //build the dimension
    dimensionMaker(partFeat, "Angle3Pt", references2d, references3d);
}

//===========================================================================
// TechDraw_AreaDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawAreaDimension)

CmdTechDrawAreaDimension::CmdTechDrawAreaDimension()
    : Command("TechDraw_AreaDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Area Dimension");
    sToolTipText = QT_TR_NOOP("Inserts a dimension showing the area of the selected face");
    sWhatsThis = "TechDraw_AreaDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_AreaDimension";
}

void CmdTechDrawAreaDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execArea(this);
}

bool CmdTechDrawAreaDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

//! upstream e33c983614: the area of one face, as a dimension's value
void execArea(Gui::Command* cmd)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);
    ReferenceVector face2d;
    ReferenceVector face3d;
    std::string message;
    if (!partFeat
        || !TechDraw::pickAreaFace(references2d, references3d, face2d, face3d, message)) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QCoreApplication::translate("TechDraw", message.c_str()));
        return;
    }

    dimensionMaker(partFeat, "Area", face2d, face3d);
}

//! link 3D geometry to Dimension(s) on a Page
//TODO: should we present all potential Dimensions from all Pages?
//===========================================================================
// TechDraw_LinkDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawLinkDimension)

CmdTechDrawLinkDimension::CmdTechDrawLinkDimension()
    : Command("TechDraw_LinkDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Link Dimension to 3D Geometry");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_LinkDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_LinkDimension";
}

void CmdTechDrawLinkDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    TechDraw::DrawPage* page = DrawGuiUtil::findPage(this);
    if (!page) {
        return;
    }

    bool result = _checkSelection(this, 2);
    if (!result) {
        return;
    }

    std::vector<Gui::SelectionObject> selection = getSelection().getSelectionEx(
        nullptr, App::DocumentObject::getClassTypeId(), Gui::ResolveMode::NoResolve);

    App::DocumentObject* obj3D = nullptr;
    std::vector<App::DocumentObject*> parts;
    std::vector<std::string> subs;

    std::vector<Gui::SelectionObject>::iterator itSel = selection.begin();
    for (; itSel != selection.end(); itSel++) {
        obj3D = ((*itSel).getObject());
        std::vector<std::string> subList = (*itSel).getSubNames();
        for (auto& s : subList) {
            parts.push_back(obj3D);
            subs.push_back(s);
        }
    }

    if (!obj3D) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("There is no 3D object in your selection"));
        return;
    }

    if (subs.empty()) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("There are no 3D Edges or Vertices in your selection"));
        return;
    }


    // dialog to select the Dimension to link
    DrawGuiUtil::showCreationDialog(new TaskDlgLinkDim(parts, subs, page));

    page->getDocument()->recompute();//still need to recompute in Gui. why?
}

bool CmdTechDrawLinkDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    bool taskInProgress = false;
    if (havePage) {
        taskInProgress = Gui::Control().activeDialog();
    }
    return (havePage && haveView && !taskInProgress);
}

//===========================================================================
// TechDraw_ExtentGroup
//===========================================================================

DEF_STD_CMD_ACL(CmdTechDrawExtentGroup)

CmdTechDrawExtentGroup::CmdTechDrawExtentGroup()
    : Command("TechDraw_ExtentGroup")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Extent Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_ExtentGroup";
    sStatusTip = sToolTipText;
    //    eType           = ForEdit;
}

void CmdTechDrawExtentGroup::activated(int iMsg)
{
    //    Base::Console().Message("CMD::ExtentGrp - activated(%d)\n", iMsg);
    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    Gui::ActionGroup* pcAction = qobject_cast<Gui::ActionGroup*>(_pcAction);
    pcAction->setIcon(pcAction->actions().at(iMsg)->icon());
    switch (iMsg) {
        case 0:
            execExtent(this, 0);
            break;
        case 1:
            execExtent(this, 1);
            break;
        default:
            Base::Console().Message("CMD::ExtGrp - invalid iMsg: %d\n", iMsg);
    };
}

Gui::Action* CmdTechDrawExtentGroup::createAction()
{
    Gui::ActionGroup* pcAction = new Gui::ActionGroup(this, Gui::getMainWindow());
    pcAction->setDropDownMenu(true);
    applyCommandData(this->className(), pcAction);

    QAction* p1 = pcAction->addAction(QString());
    p1->setIcon(Gui::BitmapFactory().iconFromTheme("TechDraw_HorizontalExtentDimension"));
    p1->setObjectName(QStringLiteral("TechDraw_HorizontalExtentDimension"));
    p1->setWhatsThis(QStringLiteral("TechDraw_HorizontalExtentDimension"));
    QAction* p2 = pcAction->addAction(QString());
    p2->setIcon(Gui::BitmapFactory().iconFromTheme("TechDraw_VerticalExtentDimension"));
    p2->setObjectName(QStringLiteral("TechDraw_VerticalExtentDimension"));
    p2->setWhatsThis(QStringLiteral("TechDraw_VerticalExtentDimension"));

    _pcAction = pcAction;
    languageChange();

    pcAction->setIcon(p1->icon());
    int defaultId = 0;
    pcAction->setProperty("defaultAction", QVariant(defaultId));

    return pcAction;
}

void CmdTechDrawExtentGroup::languageChange()
{
    Command::languageChange();

    if (!_pcAction) {
        return;
    }
    Gui::ActionGroup* pcAction = qobject_cast<Gui::ActionGroup*>(_pcAction);
    QList<QAction*> a = pcAction->actions();

    QAction* arc1 = a[0];
    arc1->setText(QApplication::translate("CmdTechDrawExtentGroup", "Horizontal Extent"));
    arc1->setToolTip(
        QApplication::translate("TechDraw_HorizontalExtent", "Insert Horizontal Extent Dimension"));
    arc1->setStatusTip(arc1->toolTip());
    QAction* arc2 = a[1];
    arc2->setText(QApplication::translate("CmdTechDrawExtentGroup", "Vertical Extent"));
    arc2->setToolTip(QApplication::translate("TechDraw_VerticalExtentDimension",
                                             "Insert Vertical Extent Dimension"));
    arc2->setStatusTip(arc2->toolTip());
}

bool CmdTechDrawExtentGroup::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this, false);
    return (havePage && haveView);
}

//===========================================================================
// TechDraw_HorizontalExtentDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawHorizontalExtentDimension)

CmdTechDrawHorizontalExtentDimension::CmdTechDrawHorizontalExtentDimension()
    : Command("TechDraw_HorizontalExtentDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Horizontal Extent Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_HorizontalExtentDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_HorizontalExtentDimension";
}

void CmdTechDrawHorizontalExtentDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);

    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execExtent(this, 0);
}

bool CmdTechDrawHorizontalExtentDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this, false);
    return (havePage && haveView);
}

void execExtent(Gui::Command* cmd, int direction)
{
    bool result = _checkDrawViewPart(cmd);
    if (!result) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("No View of a Part in selection."));
        return;
    }

    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);

    //Define the geometric configuration required for a extent dimension
    StringVector acceptableGeometry({"Edge"});
    std::vector<int> minimumCounts({1});
    std::vector<DimensionGeometryType> acceptableDimensionGeometrys({isMultiEdge,
                                                                     isHorizontal,
                                                                     isVertical,
                                                                     isDiagonal,
                                                                     isCircle,
                                                                     isEllipse,
                                                                     isBSplineCircle,
                                                                     isBSpline,
                                                                     isZLimited});

    //what 2d geometry configuration did we receive?
    DimensionGeometryType geometryRefs2d = validateDimSelection(
        references2d, acceptableGeometry, minimumCounts, acceptableDimensionGeometrys);
    if (geometryRefs2d == TechDraw::isInvalid) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Can not make 2d extent dimension from selection"));
        return;
    }
    //what 3d geometry configuration did we receive?
    DimensionGeometryType geometryRefs3d;
    if (geometryRefs2d == TechDraw::isViewReference && !references3d.empty()) {
        geometryRefs3d = validateDimSelection3d(partFeat,
                                                references3d,
                                                acceptableGeometry,
                                                minimumCounts,
                                                acceptableDimensionGeometrys);
        if (geometryRefs3d == isInvalid) {
            QMessageBox::warning(Gui::getMainWindow(),
                                 QObject::tr("Incorrect Selection"),
                                 QObject::tr("Can not make 3d extent dimension from selection"));
            return;
        }
    }

    if (references3d.empty()) {
        std::vector<std::string> edgeNames;
        for (auto& ref : references2d) {
            if (ref.getSubName().empty()) {
                continue;
            }
            std::string geomType = DrawUtil::getGeomTypeFromName(ref.getSubName());
            if (geomType == "Edge") {
                edgeNames.push_back(ref.getSubName());
            }
        }
        DrawDimHelper::makeExtentDim(partFeat, edgeNames,
                                     direction);//0 - horizontal, 1 - vertical
    } else {
        DrawDimHelper::makeExtentDim3d(partFeat,
                                       references3d,
                                       direction);//0 - horizontal, 1 - vertical
    }
}

//===========================================================================
// TechDraw_VerticalExtentDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawVerticalExtentDimension)

CmdTechDrawVerticalExtentDimension::CmdTechDrawVerticalExtentDimension()
    : Command("TechDraw_VerticalExtentDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Vertical Extent Dimension");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_VerticalExtentDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_VerticalExtentDimension";
}

void CmdTechDrawVerticalExtentDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);

    Gui::TaskView::TaskDialog* dlg = Gui::Control().activeDialog();
    if (dlg) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Task In Progress"),
                             QObject::tr("Close active task dialog and try again."));
        return;
    }

    execExtent(this, 1);
}

bool CmdTechDrawVerticalExtentDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this, false);
    return (havePage && haveView);
}

//===========================================================================
// TechDraw_DimensionRepair
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawDimensionRepair)

CmdTechDrawDimensionRepair::CmdTechDrawDimensionRepair()
    : Command("TechDraw_DimensionRepair")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Repair Dimension References");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_DimensionRepair";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_DimensionRepair";
}

void CmdTechDrawDimensionRepair::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    std::vector<App::DocumentObject*> dimObjs =
        getSelection().getObjectsOfType(TechDraw::DrawViewDimension::getClassTypeId());
    TechDraw::DrawViewDimension* dim = nullptr;
    if (dimObjs.empty()) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("There is no Dimension in your selection"));
        return;
    } else {
        dim = static_cast<TechDraw::DrawViewDimension*>(dimObjs.at(0));
    }

    //    ReferenceVector references2d;
    //    ReferenceVector references3d;
    //    //TechDraw::DrawViewPart* partFeat =
    //    TechDraw::getReferencesFromSelection(references2d, references3d);

    //    Gui::Control().showDialog(new TaskDlgDimReference(dim, references2d, references3d));
    DrawGuiUtil::showCreationDialog(new TaskDlgDimReference(dim));
}

bool CmdTechDrawDimensionRepair::isActive(void)
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    bool taskInProgress = false;
    if (havePage) {
        taskInProgress = Gui::Control().activeDialog();
    }
    return (havePage && haveView && !taskInProgress);
}

//NOTE: to be deprecated.  revisions to the basic dimension allows it to handle
//everything that the Landmark Dimension was created to handle.
//===========================================================================
// TechDraw_LandmarkDimension
//===========================================================================

DEF_STD_CMD_A(CmdTechDrawLandmarkDimension)

CmdTechDrawLandmarkDimension::CmdTechDrawLandmarkDimension()
    : Command("TechDraw_LandmarkDimension")
{
    sAppModule = "TechDraw";
    sGroup = QT_TR_NOOP("TechDraw");
    sMenuText = QT_TR_NOOP("Insert Landmark Dimension - EXPERIMENTAL");
    sToolTipText = sMenuText;
    sWhatsThis = "TechDraw_LandmarkDimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_LandmarkDimension";
}

void CmdTechDrawLandmarkDimension::activated(int iMsg)
{
    Q_UNUSED(iMsg);
    bool result = _checkSelection(this, 3);
    if (!result) {
        return;
    }

    const std::vector<App::DocumentObject*> objects =
        getSelection().getObjectsOfType(Part::Feature::getClassTypeId());//??
    if (objects.size() != 2) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Select two point objects of the model, and one view."));
        return;
    }

    const std::vector<App::DocumentObject*> views =
        getSelection().getObjectsOfType(TechDraw::DrawViewPart::getClassTypeId());
    if (views.size() != 1) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Select two point objects of the model, and one view."));
        return;
    }

    TechDraw::DrawViewPart* dvp = static_cast<TechDraw::DrawViewPart*>(views.front());

    std::vector<App::DocumentObject*> refs2d;

    std::vector<std::string> subs;
    subs.emplace_back("Vertex1");
    subs.emplace_back("Vertex1");
    TechDraw::DrawPage* page = dvp->findParentPage();
    std::string parentName = dvp->getNameInDocument();
    std::string PageName = page->getNameInDocument();

    TechDraw::LandmarkDimension* dim = nullptr;
    std::string FeatName = getUniqueObjectName("LandmarkDim", page);

    openCommand(QT_TRANSLATE_NOOP("Command", "Create Dimension"));
    Gui::cmdAppDocument(page,std::ostringstream() <<
            "addObject('TechDraw::LandmarkDimension','" << FeatName << "')");
    dim = Base::freecad_dynamic_cast<TechDraw::LandmarkDimension>(
            getDocument()->getObject(FeatName.c_str()));
    Gui::cmdAppObjectArgs(dim, "translateLabel('LandmarkDimension', 'LandmarkDim', '%s')", FeatName);

    if (objects.size() == 2) {
        //what about distanceX and distanceY??
        Gui::cmdAppObjectArgs(dim, "Type = 'Distance'"); 
        refs2d.push_back(dvp);
        refs2d.push_back(dvp);
    }
    //    } else if (objects.size() == 3) {             //not implemented yet
    //        doCommand(Doc, "App.activeDocument().%s.Type = '%s'", FeatName.c_str(), "Angle3Pt");
    //        refs2d.push_back(dvp);
    //        refs2d.push_back(dvp);
    //        refs2d.push_back(dvp);
    //        //subs.push_back("Vertex1");
    //        //subs.push_back("Vertex1");
    //        //subs.push_back("Vertex1");
    //    }

    dim = dynamic_cast<TechDraw::LandmarkDimension*>(getDocument()->getObject(FeatName.c_str()));
    if (!dim) {
        THROWM(Base::TypeError, "CmdTechDrawLandmarkDimension - dim not found\n")
    }
    dim->References2D.setValues(refs2d, subs);
    dim->References3D.setValues(objects, subs);
    Gui::cmdAppObjectArgs(page, "addView(%s)", getObjectCmd(dim));

    updateActive();
    commitCommand();
}

bool CmdTechDrawLandmarkDimension::isActive()
{
    bool havePage = DrawGuiUtil::needPage(this);
    bool haveView = DrawGuiUtil::needView(this);
    return (havePage && haveView);
}

//------------------------------------------------------------------------------

void CreateTechDrawCommandsDims()
{
    Gui::CommandManager& rcCmdMgr = Gui::Application::Instance->commandManager();

    rcCmdMgr.addCommand(new CmdTechDrawDimension());
    rcCmdMgr.addCommand(new CmdTechDrawNextToolMode());
    rcCmdMgr.addCommand(new CmdTechDrawRadiusDimension());
    rcCmdMgr.addCommand(new CmdTechDrawDiameterDimension());
    rcCmdMgr.addCommand(new CmdTechDrawLengthDimension());
    rcCmdMgr.addCommand(new CmdTechDrawHorizontalDimension());
    rcCmdMgr.addCommand(new CmdTechDrawVerticalDimension());
    rcCmdMgr.addCommand(new CmdTechDrawAngleDimension());
    rcCmdMgr.addCommand(new CmdTechDraw3PtAngleDimension());
    rcCmdMgr.addCommand(new CmdTechDrawAreaDimension());
    rcCmdMgr.addCommand(new CmdTechDrawExtentGroup());
    rcCmdMgr.addCommand(new CmdTechDrawVerticalExtentDimension());
    rcCmdMgr.addCommand(new CmdTechDrawHorizontalExtentDimension());
    rcCmdMgr.addCommand(new CmdTechDrawLinkDimension());
    rcCmdMgr.addCommand(new CmdTechDrawLandmarkDimension());
    rcCmdMgr.addCommand(new CmdTechDrawDimensionRepair());
}

//! The group after the extension dimensions it holds: a group takes its
//! commands by name, and finds only those made already
void CreateTechDrawCommandsDimGroup()
{
    Gui::CommandManager& rcCmdMgr = Gui::Application::Instance->commandManager();
    rcCmdMgr.addCommand(new CmdTechDrawCompDimensionTools());
}

//------------------------------------------------------------------------------

//Common code to build a dimension feature
DrawViewDimension* dimensionMaker(TechDraw::DrawViewPart* dvp,
                                  std::string dimType,
                                  ReferenceVector references2d,
                                  ReferenceVector references3d,
                                  bool doPosition)
{
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Create Dimension"));
    DrawViewDimension* dim = makeDimension(dvp, dimType, references2d, references3d);

    if (doPosition)
        positionDimText(dim);
    Gui::Command::updateActive();
    Gui::Command::commitCommand();

    // Select only the newly created dimension
    Gui::Selection().clearSelection();
    Gui::Selection().addSelection(dvp->getDocument()->getName(), dim->getNameInDocument());
    return dim;
}

//! the dimension on the page of \a dvp, in whatever transaction runs: none of
//! its own, no position, no selection (upstream 26.3's dimMaker)
DrawViewDimension* makeDimension(TechDraw::DrawViewPart* dvp,
                                 const std::string& dimType,
                                 const ReferenceVector& references2d,
                                 const ReferenceVector& references3d)
{
    TechDraw::DrawPage* page = dvp->findParentPage();
    TechDraw::DrawViewDimension* dim = nullptr;
    std::string dimName = dvp->getDocument()->getUniqueObjectName("Dimension");

    Gui::cmdAppDocument(page,std::ostringstream() <<
            "addObject('TechDraw::DrawViewDimension','" << dimName << "')");
    dim = Base::freecad_dynamic_cast<TechDraw::DrawViewDimension>(
            dvp->getDocument()->getObject(dimName.c_str()));
    if (!dim) {
        THROWM(Base::TypeError, "CmdTechDrawNewDiameterDimension - dim not found\n")
    }

    Gui::cmdAppObjectArgs(dim, "translateLabel('DrawViewDimension', 'Dimension', '%s')", dimName);
    Gui::cmdAppObjectArgs(dim, "Type = '%s'", dimType); 
    Gui::cmdAppObjectArgs(dim, "MeasureType = '%s'", "Projected");

    //always have References2D, even if only for the parent DVP
    dim->setReferences2d(references2d);
    dim->setReferences3d(references3d);

    Gui::cmdAppObjectArgs(page, "addView(%s)", dim->getFullName(/*python*/true));
    dim->recomputeFeature();
    return dim;
}

//position the Dimension text on the view; \a offsetIndex steps a coordinate
//dimension's text away from the one before it
void positionDimText(DrawViewDimension* dim, int offsetIndex)
{
    if (dim->Type.isValue("Area")) {
        // up and to the right of where the leader ends, for the leader to show
        const Base::Vector3d centre = dim->getAreaPoint().onFace;
        const double fontSize = Preferences::dimFontSizeMM();
        dim->X.setValue(centre.x + 2.0 * fontSize);
        dim->Y.setValue(-centre.y + 2.0 * fontSize);
        return;
    }
    TechDraw::pointPair pp = dim->getLinearPoints();
    Base::Vector3d mid = (pp.first() + pp.second()) / 2.0;
    dim->X.setValue(mid.x);
    double fontSize = Preferences::dimFontSizeMM();
    dim->Y.setValue(-mid.y + (offsetIndex * 1.5 + 0.5) * fontSize);
}
//===========================================================================
// Selection Validation Helpers
//===========================================================================

//! common checks of Selection for Dimension commands
//non-empty selection, no more than maxObjs selected and at least 1 DrawingPage exists
bool _checkSelection(Gui::Command* cmd, unsigned maxObjs)
{
    std::vector<Gui::SelectionObject> selection = cmd->getSelection().getSelectionEx();
    if (selection.empty()) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Select an object first"));
        return false;
    }

    const std::vector<std::string> SubNames = selection[0].getSubNames();
    if (SubNames.size() > maxObjs) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Too many objects selected"));
        return false;
    }

    std::vector<App::DocumentObject*> pages =
        cmd->getDocument()->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
    if (pages.empty()) {
        QMessageBox::warning(Gui::getMainWindow(),
                             QObject::tr("Incorrect Selection"),
                             QObject::tr("Create a page first."));
        return false;
    }
    return true;
}

bool _checkDrawViewPart(Gui::Command* cmd)
{
    std::vector<Gui::SelectionObject> selection = cmd->getSelection().getSelectionEx();
    for (auto& sel : selection) {
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(sel.getObject());
        if (dvp) {
            return true;
        }
    }
    return false;
}
