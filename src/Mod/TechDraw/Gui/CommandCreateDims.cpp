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
#include <functional>
#include <iomanip>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include <QActionGroup>
#include <QApplication>
#include <QMenu>
#include <QTimer>
#include <QKeyEvent>
#include <QMessageBox>
#include <QMouseEvent>
#include <QStringList>

#include <BRepAdaptor_Curve.hxx>
#include <Precision.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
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
#include <Gui/InputHint.h>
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
 * clicks; Esc and the right button, which opens its menu, are its own. One
 * step per dimension
 * placed: the transaction opens with the first preview, is aborted when the
 * preview is remade, cleared or the tool ends, and committed when it is
 * placed. While the tool waits for picks nothing is open.
 *
 * All of it without a keyboard too (register 924): the right button, the menu
 * key and a finger held on the page open its menu.
 */
class TDHandlerDimension: public TechDrawHandler, public Gui::SelectionObserver
{
public:
    TDHandlerDimension(ReferenceVector refs,
                       ReferenceVector refs3d,
                       TechDraw::DrawViewPart* view)
        : SelectionObserver(true)
        , initialSelection(std::move(refs))
        , initialSelection3d(std::move(refs3d))
        , partFeat(view)
    {}
    ~TDHandlerDimension() override
    {
        // a tool deleted with a preview made: nothing of it stays
        abortOwn();
    }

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
        deletedObject = App::GetApplication().signalDeletedObject.connect(
            [this](const App::DocumentObject& obj) { slotDeletedObject(obj); });
        handleInitialSelection();
        updateHint();
    }

    void deactivated() override
    {
        // ended: it hears of no selection from here (register 577) -- it is
        // deleted later, and its page may be gone by then
        detachSelection();
        deletedObject.disconnect();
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

    void dropPreview() override
    {
        if (!dims.empty()) {
            clearAndRestart();
        }
    }

    //! the next dimension the picks make (TechDraw_NextToolMode, M)
    void iterateToolMode() override
    {
        if (!modes.empty()) {
            takeMode((mode + 1) % modes.size());
        }
    }

    //! all the tool can do now, the picks and the preview as they are
    void fillMenu(QMenu* menu, const QPoint& viewportPos) override
    {
        // the preview at the menu's place, where Place Dimension leaves it: a
        // finger held there moved no mouse
        mousePos = viewportPos;
        followMouse();
        if (modes.size() > 1) {
            auto group = new QActionGroup(menu);
            for (size_t i = 0; i < modes.size(); ++i) {
                QAction* action = addMenuEntry(menu, "ToolMode", modes[i].label, {}, [this, i]() {
                    takeMode(i);
                });
                action->setCheckable(true);
                action->setChecked(i == mode);
                group->addAction(action);
            }
            menu->addSeparator();
            addMenuEntry(menu,
                         "ToolNextMode",
                         QObject::tr("Next Dimension Type"),
                         nextToolModeKeys(),
                         [this]() { iterateToolMode(); });
        }
        if (!dims.empty()) {
            addMenuEntry(menu, "ToolPlace", QObject::tr("Place Dimension Here"), {}, [this]() {
                finalizeCommand();// may end the tool: nothing of it after
            });
        }
        if (!picked.empty()) {
            menu->addSeparator();
            addMenuEntry(menu, "ToolTakeBack", QObject::tr("Take Back Last Pick"), {}, [this]() {
                takeBackLast();
            });
            addMenuEntry(menu, "ToolClear", QObject::tr("Clear Picks"), {}, [this]() {
                Gui::Selection().clearSelection();
                clearAndRestart();
            });
        }
        TechDrawHandler::fillMenu(menu, viewportPos);
    }

    std::list<Gui::InputHint> getToolHints() const override
    {
        using UI = Gui::InputHint::UserInput;
        std::list<Gui::InputHint> hints;
        if (dims.empty()) {
            hints.push_back({QObject::tr("%1 pick edges, vertexes or a face"), {UI::MouseLeft}});
        }
        else {
            hints.push_back({QObject::tr("%1 place it on empty paper, or pick more"),
                             {UI::MouseLeft}});
        }
        const QKeySequence next = nextToolModeKeys();
        if (modes.size() > 1 && next.count() == 1
            && next[0].keyboardModifiers() == Qt::NoModifier) {
            hints.push_back({QObject::tr("%1 next type"), {UI(next[0].key())}});
        }
        hints.push_back({QObject::tr("%1 menu"), {UI::MouseRight}});
        hints.push_back({QObject::tr("%1 exit"), {UI::KeyEscape}});
        return hints;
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
        if (event->button() != Qt::LeftButton) {
            TechDrawHandler::mouseReleaseEvent(event);
            return;
        }
        mousePos = event->pos();
        bool finalize = true;

        if (haveRemoved) {
            finalize = false;
            dropPick(removedRef);
            if (!selectionEmpty()) {
                if (!makeAppropriateDimension()) {
                    say(refusal);
                }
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
                picked.push_back(addedRef);
                if (&picks == &selFaces && picks.size() > 1 && !dims.empty()) {
                    // An area is one face's: with it on the way to its place, a
                    // face under the click is paper (register 1109) -- another
                    // one, or a section's cut, which lies over the view's own
                    deselect(addedRef);
                    dropPick(addedRef);
                    finalizeCommand();// may end the tool: nothing of it after
                    return;
                }
                if (DrawUtil::getGeomTypeFromName(addedRef.getSubName()) == "Face") {
                    // the area's leader ends where its face was clicked
                    QPointF p = toViewLocal(mousePos);
                    areaLeaderPoint = Base::Vector3d(Rez::appX(p.x()), Rez::appX(p.y()), 0.0);
                    hasAreaLeaderPoint = true;
                }
                if (!makeAppropriateDimension()) {
                    // not a pick that makes a dimension: let go of it
                    deselect(addedRef);
                    dropPick(addedRef);
                    if (&picks == &selFaces && !dims.empty()) {
                        // a face under the paper's click: the dimension is placed
                        finalize = true;
                    }
                    else {
                        // not taken: the status bar says why (register 604)
                        say(refusal);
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
    QPoint mousePos;
    //! the picks by kind; selWhole whole model objects, noVector edges no
    //! dimension measures
    ReferenceVector selPoints, selLine, selCircleArc, selEllipseArc, selSplineAndCo, selFaces,
        selWhole, noVector;
    //! the same picks, in the order they were made
    ReferenceVector picked;
    //! one dimension the picks make: its step's name, and how it is made
    struct Mode
    {
        const char* name;
        QString label;//!< in the tool's menu
        std::function<void()> make;
    };
    //! the dimensions the picks make, in M's order, and the one previewed
    std::vector<Mode> modes;
    size_t mode = 0;
    //! what the previewed distance measures, remade as the mouse turns it
    ReferenceVector distanceRefs;
    //! why the picks make no dimension
    QString refusal;
    ReferenceEntry addedRef {nullptr, std::string()};
    ReferenceEntry removedRef {nullptr, std::string()};
    bool haveAdded = false;
    bool haveRemoved = false;
    ReferenceVector initialSelection;
    ReferenceVector initialSelection3d;
    TechDraw::DrawViewPart* partFeat = nullptr;
    std::vector<DrawViewDimension*> dims;
    bool blockRemoveSel = false;
    Base::Vector3d areaLeaderPoint;
    bool hasAreaLeaderPoint = false;
    fastsignals::scoped_connection deletedObject;
    //! what the end of the tool waits on, gone with it
    QObject ending;
    //! whether this tool's transaction is open, and its id
    bool open = false;
    int tid = 0;

    // -- transactions

    //! the preview is remade: what it was is taken back, a new step opens.
    //! Persistent: the step lives past the input that opened it, across the
    //! moves and picks to the placing click (docs/MultiViewEdit.md sec 12.2
    //! rule 5), and the tool ends it itself. The step it replaces gives it
    //! its view (sec 12.9, register 646): renamed on a mouse move, it took
    //! the view of whatever input came last, or none -- "Add distanceX
    //! dimension" was every view's, and another page's Ctrl+Z took it.
    void restartCommand(const char* name)
    {
        special = Special::None;
        auto& app = App::GetApplication();
        const int input = app.getInputView();
        int view = ownOpen() ? app.getStepView(tid) : input;
        // none to keep, and no view's input: the page the tool works on
        if (!view && partFeat) {
            auto page = partFeat->findParentPage();
            auto gdoc = page ? Gui::Application::Instance->getDocument(page->getDocument())
                             : nullptr;
            if (gdoc)
                view = gdoc->undoViewIdOf(page);
        }
        abortOwn();
        app.setInputView(view);
        tid = app.setActiveTransaction(name, /*persist*/ true);
        // Started with a selection, the first is the step the command opened
        // as it began (Gui::Command's AutoTransaction), only renamed here:
        // it keeps the view of the input that ran the command -- none, from
        // a toolbar or a script -- so it is booked here (register 646)
        app.rebookActiveTransaction(view);
        app.setInputView(input);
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

    //! The view it works on or an object picked is deleted: nothing of them
    //! is followed from here, they may be freed next, and the tool ends as by
    //! Esc once the event that deleted them is over (register 1521)
    void slotDeletedObject(const App::DocumentObject& obj)
    {
        std::erase_if(dims, [&obj](const DrawViewDimension* dim) { return dim == &obj; });
        const bool wasPicked = std::ranges::any_of(picked, [&obj](const ReferenceEntry& ref) {
            return ref.holds(obj);
        });
        if (partFeat != &obj && !wasPicked) {
            return;
        }
        clearRefVectors();
        initialSelection.clear();
        initialSelection3d.clear();
        modes.clear();
        mode = 0;
        distanceRefs.clear();
        partFeat = nullptr;
        dims.clear();
        QTimer::singleShot(0, &ending, [this]() { quit(); });
    }

    //! nothing picked, nothing previewed, nothing open
    void clearAndRestart()
    {
        abortOwn();
        special = Special::None;
        clearRefVectors();
        modes.clear();
        mode = 0;
        distanceRefs.clear();
        partFeat = nullptr;
        dims.clear();
        hasAreaLeaderPoint = false;
        updateHint();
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
        // picks in the view; else model geometry picked with the view, as
        // the separate tools take it (register 604)
        ReferenceVector initial;
        for (auto& ref : initialSelection) {
            if (!ref.getSubName().empty()) {
                initial.push_back(ref);
            }
        }
        if (initial.empty()) {
            initial = initialSelection3d;
        }
        if (initial.empty()) {
            return;
        }
        mode = 0;
        if (!isModelRef(initial[0])) {
            partFeat = dynamic_cast<TechDraw::DrawViewPart*>(initial[0].getObject());
        }
        if (!partFeat) {
            return;
        }
        for (auto& ref : initial) {
            pickVector(ref).push_back(ref);
            picked.push_back(ref);
        }
        if (!makeAppropriateDimension()) {
            say(refusal);
            clearRefVectors();
        }
    }

    //! model geometry: picked in the 3D view, not in the page's view
    static bool isModelRef(const ReferenceEntry& ref)
    {
        return !dynamic_cast<TechDraw::DrawViewPart*>(ref.getObject());
    }

    ReferenceVector& pickVector(const ReferenceEntry& ref)
    {
        if (isModelRef(ref)) {
            return modelPickVector(ref);
        }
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
                // a spline that is a circle, as the Radius tool takes it
                return std::static_pointer_cast<TechDraw::BSpline>(geom)->isCircle()
                    ? selCircleArc
                    : selSplineAndCo;
            default:
                return noVector;
        }
    }

    ReferenceVector& modelPickVector(const ReferenceEntry& ref)
    {
        if (ref.getSubName().empty()) {
            // a whole object: its extent
            return selWhole;
        }
        TopoDS_Shape shape;
        try {
            shape = ref.getGeometry();
        }
        catch (...) {
            return noVector;
        }
        if (shape.IsNull()) {
            return noVector;
        }
        switch (shape.ShapeType()) {
            case TopAbs_VERTEX:
                return selPoints;
            case TopAbs_FACE:
                return selFaces;
            case TopAbs_EDGE: {
                const TopoDS_Edge& edge = TopoDS::Edge(shape);
                BRepAdaptor_Curve curve(edge);
                switch (curve.GetType()) {
                    case GeomAbs_Line:
                        return selLine;
                    case GeomAbs_Circle:
                        return selCircleArc;
                    case GeomAbs_Ellipse:
                        return selEllipseArc;
                    case GeomAbs_BSplineCurve:
                        return TechDraw::GeometryUtils::isCircle(edge) ? selCircleArc
                                                                       : selSplineAndCo;
                    default:
                        return noVector;
                }
            }
            default:
                return noVector;
        }
    }

    //! the edge of a pick, in the view or in the model
    TopoDS_Edge edgeOf(const ReferenceEntry& ref) const
    {
        if (isModelRef(ref)) {
            try {
                TopoDS_Shape shape = ref.getGeometry();
                if (!shape.IsNull() && shape.ShapeType() == TopAbs_EDGE) {
                    return TopoDS::Edge(shape);
                }
            }
            catch (...) {
            }
            return {};
        }
        auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(ref.getObject());
        TechDraw::BaseGeomPtr geom =
            dvp ? dvp->getGeomByIndex(DrawUtil::getIndexFromName(ref.getSubName())) : nullptr;
        return geom ? geom->getOCCEdge() : TopoDS_Edge();
    }

    //! a whole circle or ellipse, not an arc of one
    bool isClosedCurve(const ReferenceEntry& ref) const
    {
        TopoDS_Edge edge = edgeOf(ref);
        if (edge.IsNull()) {
            return false;
        }
        BRepAdaptor_Curve curve(edge);
        gp_Pnt first = curve.Value(curve.FirstParameter());
        gp_Pnt last = curve.Value(curve.LastParameter());
        return first.Distance(last) < Precision::Confusion();
    }

    bool selectionEmpty() const
    {
        return selPoints.empty() && selLine.empty() && selCircleArc.empty()
            && selEllipseArc.empty() && selSplineAndCo.empty() && selFaces.empty()
            && selWhole.empty() && noVector.empty();
    }

    ReferenceVector allRefs() const
    {
        ReferenceVector result;
        for (const ReferenceVector* v :
             {&selPoints, &selLine, &selCircleArc, &selEllipseArc, &selSplineAndCo, &selFaces,
              &selWhole}) {
            result.insert(result.end(), v->begin(), v->end());
        }
        return result;
    }

    //! the edges picked, and whole model objects: what an extent measures
    ReferenceVector edgeRefs() const
    {
        ReferenceVector result;
        for (const ReferenceVector* v :
             {&selLine, &selCircleArc, &selEllipseArc, &selSplineAndCo, &selWhole}) {
            result.insert(result.end(), v->begin(), v->end());
        }
        return result;
    }

    void clearRefVectors()
    {
        for (ReferenceVector* v : {&selPoints,
                                   &selLine,
                                   &selCircleArc,
                                   &selEllipseArc,
                                   &selSplineAndCo,
                                   &selFaces,
                                   &selWhole,
                                   &noVector}) {
            v->clear();
        }
        picked.clear();
    }

    //! \a ref out of the picks
    void dropPick(const ReferenceEntry& ref)
    {
        for (ReferenceVector* v : {&pickVector(ref), &picked}) {
            v->erase(std::remove_if(v->begin(),
                                    v->end(),
                                    [&ref](const ReferenceEntry& r) {
                                        return sameRef(r, ref);
                                    }),
                     v->end());
        }
    }

    //! \a ref out of the selection, which is no click of the user's
    void deselect(const ReferenceEntry& ref)
    {
        blockRemoveSel = true;
        Gui::Selection().rmvSelection(ref.getObject()->getDocument()->getName(),
                                      ref.getObject()->getNameInDocument(),
                                      ref.getSubName().c_str());
        blockRemoveSel = false;
    }

    //! the last pick let go of: the dimension the others make, or none
    void takeBackLast()
    {
        if (picked.empty()) {
            return;
        }
        const ReferenceEntry last = picked.back();
        deselect(last);
        dropPick(last);
        if (selectionEmpty()) {
            clearAndRestart();
            return;
        }
        if (!makeAppropriateDimension()) {
            say(refusal);
        }
        followMouse();
    }

    // -- the modes: the dimensions the picks make, in M's order

    //! the dimension the picks make, the \a first of their modes; false where
    //! they make none, the preview and the modes as they were and refusal
    //! saying why
    bool makeAppropriateDimension(size_t first = 0)
    {
        std::vector<Mode> found;
        refusal.clear();
        if (!collectModes(found)) {
            return false;
        }
        modes = std::move(found);
        if (modes.empty()) {
            // one vertex, waiting for another: no preview
            abortOwn();
            special = Special::None;
            dims.clear();
            updateHint();
            return true;
        }
        mode = first % modes.size();
        makeMode();
        updateHint();
        return true;
    }

    //! the picks' dimension number \a i
    void takeMode(size_t i)
    {
        if (selectionEmpty() || i >= modes.size()) {
            return;
        }
        mode = i;
        makeMode();
        followMouse();
    }

    void makeMode()
    {
        restartCommand(modes[mode].name);
        modes[mode].make();
    }

    //! upstream 26.3's rule: with both radius and diameter on, a circle gets
    //! a diameter first and an arc a radius; the second mode the other
    static bool radiusFor(bool first, bool closed)
    {
        const bool diameter = TechDraw::TechDrawParams::getDimensioningDiameter();
        const bool radius = TechDraw::TechDrawParams::getDimensioningRadius();
        return (first && radius && !diameter) || (!first && !radius && diameter)
            || (first && radius && diameter && !closed) || (!first && radius && diameter && closed);
    }

    void addDistance(std::vector<Mode>& out,
                     const ReferenceVector& refs,
                     const char* name,
                     const QString& label = QObject::tr("Distance"))
    {
        out.push_back({name, label, [this, refs]() {
                           distanceRefs = refs;
                           createDistanceDimension("Distance", refs);
                           // horizontal or vertical as the mouse says
                           special = Special::LineOr2PointsDistance;
                       }});
    }

    void addChamfer(std::vector<Mode>& out, const ReferenceVector& refs)
    {
        out.push_back({QT_TRANSLATE_NOOP("Command", "Add distanceX chamfer dimension"),
                       QObject::tr("Chamfer"),
                       [this, refs]() {
                           distanceRefs = refs;
                           createDistanceDimension("DistanceX", refs, true);
                           special = Special::LineOr2PointsChamfer;
                       }});
    }

    void addExtent(std::vector<Mode>& out)
    {
        out.push_back({QT_TRANSLATE_NOOP("Command", "Add extent dimension"),
                       QObject::tr("Extent"),
                       [this]() {
                           createExtentDistanceDimension("DistanceX");
                       }});
    }

    void addCurve(std::vector<Mode>& out, const ReferenceEntry& ref, bool model)
    {
        const bool closed = isClosedCurve(ref);
        for (bool first : {true, false}) {
            const bool radius = radiusFor(first, closed);
            out.push_back({radius ? QT_TRANSLATE_NOOP("Command", "Add radius dimension")
                                  : QT_TRANSLATE_NOOP("Command", "Add diameter dimension"),
                           radius ? QObject::tr("Radius") : QObject::tr("Diameter"),
                           [this, ref, radius]() {
                               added(makeDim(radius ? "Radius" : "Diameter", {ref}));
                           }});
        }
        if (!closed && !model) {
            // the arc length extension's: the view's edges only
            out.push_back({QT_TRANSLATE_NOOP("Command", "Add arc length dimension"),
                           QObject::tr("Arc Length"),
                           [this, ref]() {
                               createArcLengthDimension(ref);
                           }});
        }
        addExtent(out);
    }

    //! a distance's step name by what it measures
    static const char* distanceName(const PickSizes& s)
    {
        if (s.pts == 1 && s.lns == 1) {
            return QT_TRANSLATE_NOOP("Command", "Add point to line distance dimension");
        }
        if (s.lns == 1 && s.cir == 1) {
            return QT_TRANSLATE_NOOP("Command", "Add circle to line distance dimension");
        }
        if (s.lns == 1 && s.ell == 1) {
            return QT_TRANSLATE_NOOP("Command", "Add ellipse to line distance dimension");
        }
        if (s.cir == 2) {
            return QT_TRANSLATE_NOOP("Command", "Add circle to circle distance dimension");
        }
        if (s.ell == 2) {
            return QT_TRANSLATE_NOOP("Command", "Add ellipse to ellipse distance dimension");
        }
        if (s.pts == 1) {
            return QT_TRANSLATE_NOOP("Command", "Add length dimension");
        }
        return QT_TRANSLATE_NOOP("Command", "Add distance dimension");
    }

    //! the picks in words: "a vertex and 2 edges"
    static QString describe(const PickSizes& s)
    {
        QStringList parts;
        const size_t edges = s.lns + s.cir + s.ell + s.spl;
        if (s.pts > 0) {
            parts << (s.pts == 1 ? QObject::tr("a vertex") : QObject::tr("%1 vertexes").arg(s.pts));
        }
        if (edges > 0) {
            parts << (edges == 1 ? QObject::tr("an edge") : QObject::tr("%1 edges").arg(edges));
        }
        if (s.fcs > 0) {
            parts << (s.fcs == 1 ? QObject::tr("a face") : QObject::tr("%1 faces").arg(s.fcs));
        }
        if (parts.size() < 2) {
            return parts.join(QString());
        }
        const QString last = parts.takeLast();
        return QObject::tr("%1 and %2").arg(parts.join(QStringLiteral(", ")), last);
    }

    //! the modes the picks make, in M's order (register 604: every pick the
    //! separate dimension tools take). False, and refusal says why, where the
    //! picks make none; true and none where one vertex waits for another.
    bool collectModes(std::vector<Mode>& out)
    {
        const PickSizes s {selPoints.size(),
                           selLine.size(),
                           selCircleArc.size(),
                           selEllipseArc.size(),
                           selSplineAndCo.size(),
                           selFaces.size()};
        const size_t edges = s.lns + s.cir + s.ell + s.spl;
        const ReferenceVector picks = allRefs();
        const bool model = !picks.empty() && isModelRef(picks.front());
        const QString what = describe(s);
        for (auto& ref : picks) {
            if (isModelRef(ref) != model) {
                refusal = QObject::tr("Incorrect Selection: the model's geometry and the "
                                      "view's make no dimension together; pick in one of them");
                return false;
            }
        }
        if (!noVector.empty()) {
            refusal = QObject::tr("Incorrect Selection: no dimension measures this kind of edge");
            return false;
        }
        if (s.fcs > 0) {
            if (!s.facesOnly() || !selWhole.empty()) {
                refusal = QObject::tr("Incorrect Selection: %1 make no dimension; a face makes "
                                      "an area by itself")
                              .arg(what);
                return false;
            }
            if (s.fcs > 1) {
                Base::Console().Warning("Several faces are picked: the first is measured.\n");
            }
            out.push_back({QT_TRANSLATE_NOOP("Command", "Add area dimension"),
                           QObject::tr("Area"),
                           [this]() {
                               createAreaDimension(selFaces[0]);
                           }});
            return true;
        }
        if (!selWhole.empty()) {
            // a whole model object: its extent, as the extent tools take it
            if (s.pts > 0) {
                refusal = QObject::tr("Incorrect Selection: %1 and a whole object make no "
                                      "dimension; a whole object makes an extent with edges")
                              .arg(what);
                return false;
            }
            addExtent(out);
            return true;
        }
        if (edges == 0) {
            if (s.pts == 1) {
                return true;
            }
            if (s.pts == 2) {
                const ReferenceVector two {selPoints[0], selPoints[1]};
                addDistance(out, two, QT_TRANSLATE_NOOP("Command", "Add distance dimension"));
                if (!model && isDiagonal(two)) {
                    addChamfer(out, two);
                }
                return true;
            }
            if (!model) {
                out.push_back({QT_TRANSLATE_NOOP("Command", "Add horizontal chain dimensions"),
                               QObject::tr("Chain"),
                               [this]() {
                                   createChainDimension("DistanceX");
                               }});
                out.push_back(
                    {QT_TRANSLATE_NOOP("Command", "Add horizontal coordinate dimensions"),
                     QObject::tr("Coordinates"),
                     [this]() {
                         createCoordDimension("DistanceX");
                     }});
            }
            if (s.pts == 3) {
                // the angle at each vertex in turn
                for (size_t at : {0, 1, 2}) {
                    out.push_back({QT_TRANSLATE_NOOP("Command", "Add 3-points angle dimension"),
                                   QObject::tr("Angle at Vertex %1").arg(at + 1),
                                   [this, at]() {
                                       added(makeDim("Angle3Pt",
                                                     {selPoints[at],
                                                      selPoints[(at + 1) % 3],
                                                      selPoints[(at + 2) % 3]}));
                                   }});
                }
            }
            if (out.empty()) {
                // chains and coordinates are the view's: the model's vertexes
                // make distances and angles only
                refusal = QObject::tr("Incorrect Selection: %1 of the model make no dimension; "
                                      "pick 2 or 3 of them, or pick in the view")
                              .arg(what);
                return false;
            }
            return true;
        }
        if (s.pts == 1 && edges == 1) {
            const ReferenceEntry edge = edgeRefs().front();
            addDistance(out, {selPoints[0], edge}, distanceName(s));
            if (s.cir + s.ell == 1) {
                addExtent(out);
            }
            return true;
        }
        if (s.pts > 0) {
            refusal = s.pts == 1
                ? QObject::tr("Incorrect Selection: %1 make no dimension; pick one vertex and "
                              "one edge, or edges alone for an extent")
                      .arg(what)
                : QObject::tr("Incorrect Selection: %1 make no dimension; pick vertexes alone, "
                              "or one vertex and one edge")
                      .arg(what);
            return false;
        }
        if (edges == 1) {
            if (s.lns == 1) {
                addDistance(out,
                            {selLine[0]},
                            QT_TRANSLATE_NOOP("Command", "Add length dimension"),
                            QObject::tr("Length"));
                if (!model && isDiagonal({selLine[0]})) {
                    addChamfer(out, {selLine[0]});
                }
                addExtent(out);
            }
            else if (s.cir + s.ell == 1) {
                addCurve(out, s.cir ? selCircleArc[0] : selEllipseArc[0], model);
            }
            else {
                if (!model) {
                    out.push_back({QT_TRANSLATE_NOOP("Command", "Add edge length dimension"),
                                   QObject::tr("Length"),
                                   [this]() {
                                       createArcLengthDimension(selSplineAndCo[0]);
                                   }});
                }
                addExtent(out);
            }
            return true;
        }
        if (edges == 2) {
            const ReferenceVector two = edgeRefs();
            const bool angle = s.lns == 2
                && (model ? TechDraw::isValidMultiEdge3d(partFeat, two)
                          : TechDraw::isValidMultiEdge(two))
                    == TechDraw::isAngle;
            if (angle) {
                out.push_back({QT_TRANSLATE_NOOP("Command", "Add angle dimension"),
                               QObject::tr("Angle"),
                               [this, two]() {
                                   added(makeDim("Angle", two));
                               }});
            }
            else {
                addDistance(out, two, distanceName(s));
            }
            addExtent(out);
            return true;
        }
        // three edges or more: their extent
        addExtent(out);
        return true;
    }

    //! say why the picks make no dimension, in the status bar
    static void say(const QString& why)
    {
        if (!why.isEmpty()) {
            Gui::getMainWindow()->showMessage(why, 6000);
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

    //! a dimension of these picks: the view's geometry, or the model's with
    //! the view as its 2D reference (as execDistance makes it)
    DrawViewDimension* makeDim(const std::string& type, const ReferenceVector& refs)
    {
        if (!refs.empty() && isModelRef(refs.front())) {
            return makeDimension(partFeat, type, {ReferenceEntry(partFeat, std::string())}, refs);
        }
        return makeDimension(partFeat, type, refs, {});
    }

    void createAreaDimension(const ReferenceEntry& ref)
    {
        DrawViewDimension* dim = makeDim("Area", {ref});
        if (hasAreaLeaderPoint && !isModelRef(ref)) {
            // the leader ends where the face was clicked
            dim->UseAreaLeaderPoint.setValue(true);
            dim->AreaLeaderPoint.setValue(areaLeaderPoint);
            dim->recomputeFeature();
        }
        hasAreaLeaderPoint = false;
        added(dim);
    }

    void createArcLengthDimension(const ReferenceEntry& ref)
    {
        added(makeArcLengthDimension(ref));
    }

    void createDistanceDimension(const std::string& type,
                                 const ReferenceVector& refs,
                                 bool chamfer = false)
    {
        DrawViewDimension* dim = makeDim(type, refs);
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

    //! the extent of the edges picked -- the extent tools take edges only
    void createExtentDistanceDimension(const std::string& type)
    {
        special = Special::ExtentDistance;
        const int direction = type == "DistanceY" ? 1 : 0;
        const ReferenceVector edges = edgeRefs();
        if (!edges.empty() && isModelRef(edges.front())) {
            added(DrawDimHelper::makeExtentDim3d(partFeat, edges, direction));
            return;
        }
        std::vector<std::string> names;
        for (auto& ref : edges) {
            names.push_back(ref.getSubName());
        }
        added(DrawDimHelper::makeExtentDim(partFeat, names, direction));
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
        createDistanceDimension(newType, distanceRefs, chamfer);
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
        "empty paper places it. The right button, or a finger held on the page, opens a menu\n"
        "of all the tool can do; Esc ends the tool.");
    sWhatsThis = "TechDraw_Dimension";
    sStatusTip = sToolTipText;
    sPixmap = "TechDraw_Dimension";
    sAccel = "D";
    // its tool takes the picks, the placing click and the keys of the page's
    // window here, and a browser has no part in that
    eType |= OwnWindowOnly;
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
    // The page as every page command takes it (register 656): the one
    // picked, the only one, the one in front -- else a wait for a click on
    // a page or a pick in the tree, after which this runs again for it
    TechDraw::DrawPage* drawPage = DrawGuiUtil::findPage(this, DrawGuiUtil::PageUse::WorkOn);
    auto vpp = drawPage ? dynamic_cast<ViewProviderPage*>(
                              Gui::Application::Instance->getViewProvider(drawPage))
                        : nullptr;
    if (!vpp) {
        return;
    }
    // the tool works in the page's window. One not open yet is opened after
    // this command is done, and the command run again in it: opening a
    // window redraws the page and sets its view's Visibility, which inside
    // the command would be an undo step of its own
    MDIViewPage* mdi = vpp->getMDIViewPage();
    QGVPage* page = vpp->getQGVPage();
    if (!mdi || !page) {
        std::string docName = drawPage->getDocument()->getName();
        std::string pageName = drawPage->getNameInDocument();
        QTimer::singleShot(0, [docName, pageName]() {
            auto doc = App::GetApplication().getDocument(docName.c_str());
            auto pageObj = doc ? doc->getObject(pageName.c_str()) : nullptr;
            auto vp = pageObj ? dynamic_cast<ViewProviderPage*>(
                                    Gui::Application::Instance->getViewProvider(pageObj))
                              : nullptr;
            if (!vp) {
                return;
            }
            vp->showMDIViewPage();
            if (auto opened = vp->getMDIViewPage()) {
                Gui::getMainWindow()->setActiveWindow(opened);
                Gui::Application::Instance->commandManager().runCommandByName(
                    "TechDraw_Dimension");
            }
        });
        return;
    }
    // one open: brought to the front as it is, its zoom kept
    Gui::getMainWindow()->setActiveWindow(mdi);
    ReferenceVector references2d;
    ReferenceVector references3d;
    TechDraw::DrawViewPart* partFeat =
        TechDraw::getReferencesFromSelection(references2d, references3d);
    // owned by the page from here (upstream cd31d0e698); model geometry
    // picked with the view is taken as the separate tools take it (604)
    page->activateHandler(new TDHandlerDimension(references2d, references3d, partFeat));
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
    TechDraw::DrawPage* page = DrawGuiUtil::findPage(this, DrawGuiUtil::PageUse::WorkOn);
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
    // one name for one command (register 610)
    DrawGuiUtil::entriesAsTheirCommands(qobject_cast<Gui::ActionGroup*>(_pcAction));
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
