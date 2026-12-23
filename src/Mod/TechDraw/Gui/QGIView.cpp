/***************************************************************************
 *   Copyright (c) 2012-2013 Luke Parry <l.parry@warwick.ac.uk>            *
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
# include <algorithm>
# include <cmath>
# include <map>
# include <string>
# include <QGraphicsSceneHoverEvent>
# include <QGraphicsSceneMouseEvent>
# include <QPainter>
# include <QPainterPathStroker>
# include <QStyleOptionGraphicsItem>
# include <QTransform>
#endif

#include <App/Application.h>
#include <App/AutoTransaction.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Precision.hxx>

#include <Base/Tools.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/DragAbort.h>
#include <QGraphicsRectItem>
#include <Gui/Selection.h>
#include <Gui/Tools.h>
#include <Gui/ViewProvider.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Gui/Command.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawProjGroup.h>
#include <Mod/TechDraw/App/DrawProjGroupItem.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawView.h>
#include <Mod/TechDraw/App/DrawViewBalloon.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>
#include <Mod/TechDraw/App/DrawGeomHatch.h>
#include <Mod/TechDraw/App/DrawHatch.h>
#include <Mod/TechDraw/App/DrawLeaderLine.h>
#include <Mod/TechDraw/App/DrawViewDetail.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/DrawViewSection.h>
#include <Mod/TechDraw/App/DrawWeldSymbol.h>
#include <Mod/TechDraw/App/TechDrawParams.h>

#include "QGIView.h"
#include "MDIViewPage.h"
#include "PageSnap.h"
#include "PreferencesGui.h"
#include "QGCustomBorder.h"
#include "QGCustomClip.h"
#include "QGCustomImage.h"
#include "QGCustomLabel.h"
#include "QGICaption.h"
#include "QGIDecoration.h"
#include "QGIEdge.h"
#include "QGIFace.h"
#include "QGISectionLine.h"
#include "QGIVertex.h"
#include "QGIViewBalloon.h"
#include "QGIViewClip.h"
#include "QGIViewDimension.h"
#include "QGSPage.h"
#include "QGVPage.h"
#include "Rez.h"
#include "ViewProviderDrawingView.h"
#include "ViewProviderPage.h"
#include "ZVALUE.h"


using namespace TechDrawGui;
using namespace TechDraw;

const float labelCaptionFudge = 0.2f;   // temp fiddle for devel

QGIView::QGIView()
    :inherited(),
     viewObj(nullptr),
     m_innerView(false),
     m_multiselectActivated(false)
{
    setCacheMode(QGraphicsItem::NoCache);
    setHandlesChildEvents(false);
    setAcceptHoverEvents(false);

    setFlag(QGraphicsItem::ItemIsSelectable, true);
    setFlag(QGraphicsItem::ItemIsMovable, true);
    setFlag(QGraphicsItem::ItemSendsScenePositionChanges, true);
    setFlag(QGraphicsItem::ItemSendsGeometryChanges, true);

    m_colNormal = prefNormalColor();
    m_colCurrent = m_colNormal;
    m_pen.setColor(m_colCurrent);

    m_decorPen.setStyle(Qt::DashLine);
    m_decorPen.setWidth(0); // 0 => 1px "cosmetic pen"

    m_label = new QGCustomLabel();
    addToGroup(m_label);
    m_border = new QGCustomBorder();
    addToGroup(m_border);
    m_caption = new QGICaption();
    addToGroup(m_caption);
    m_lock = new QGCustomImage();
    m_lock->setParentItem(m_border);
    m_lock->load(QString::fromUtf8(":/icons/TechDraw_Lock.svg"));
    QSize sizeLock = m_lock->imageSize();
    m_lockWidth = (double) sizeLock.width();
    m_lockHeight = (double) sizeLock.height();
    m_lock->hide();
}

void QGIView::onSourceChange(TechDraw::DrawView* newParent)
{
    Q_UNUSED(newParent);
}

void QGIView::isVisible(bool state)
{
    auto feat = getViewObject();
    if (!feat) return;
    auto vp = QGIView::getViewProvider(feat);
    if (!vp) return;
    Gui::ViewProviderDocumentObject* vpdo = dynamic_cast<Gui::ViewProviderDocumentObject*>(vp);
    if (!vpdo) return;
    vpdo->Visibility.setValue(state);
}

bool QGIView::isVisible()
{
    auto feat = getViewObject();
    if (!feat) return false;
    auto vp = QGIView::getViewProvider(feat);
    if (!vp) return false;
    Gui::ViewProviderDocumentObject* vpdo = dynamic_cast<Gui::ViewProviderDocumentObject*>(vp);
    if (!vpdo) return false;
    return vpdo->Visibility.getValue();
}

//Gets selection state for this view and/or eventually its children
bool QGIView::getGroupSelection()
{
    return isSelected();
}

//Set selection state for this and its children
//required for items like dimensions & balloons
void QGIView::setGroupSelection(bool isSelected)
{
    setSelected(isSelected);
}

// Set selection state of the feature (empty subName) or its sub items
void QGIView::setGroupSelection(bool isSelected, const std::vector<std::string> &subNames)
{
    Q_UNUSED(subNames);
    setGroupSelection(isSelected);
}

void QGIView::alignTo(QGraphicsItem*item, const QString &alignment)
{
    alignHash.clear();
    alignHash.insert(alignment, item);
}

QVariant QGIView::itemChange(GraphicsItemChange change, const QVariant &value)
{
    QPointF newPos(0.0, 0.0);
//    Base::Console().Message("QGIV::itemChange(%d)\n", change);
    if(change == ItemPositionChange && scene() && !m_blockWriteBack) {
        newPos = value.toPointF();            //position within parent!

        TechDraw::DrawView *viewObj = getViewObject();

        // TODO  find a better data structure for this
        // this is just a pair isn't it?
        if (viewObj->isDerivedFrom(TechDraw::DrawProjGroupItem::getClassTypeId())) {
            TechDraw::DrawProjGroupItem* dpgi = static_cast<TechDraw::DrawProjGroupItem*>(viewObj);
            TechDraw::DrawProjGroup* dpg = dpgi->getPGroup();
            if (dpg) {
                if(alignHash.size() == 1) {   //if aligned.
                    QGraphicsItem* item = alignHash.begin().value();
                    QString alignMode   = alignHash.begin().key();
                    if(alignMode == QStringLiteral("Vertical")) {
                        newPos.setX(item->pos().x());
                    } else if(alignMode == QStringLiteral("Horizontal")) {
                        newPos.setY(item->pos().y());
                    }
                }
            }
        } else {
            Gui::ViewProvider *vp = getViewProvider(viewObj);
            if (m_snapDrag && !m_snapFree) {
                snapPosition(newPos);
            }
            if (vp && !vp->isRestoring()) {
                viewObj->setPosition(Rez::appX(newPos.x()), Rez::appX(-newPos.y()));
            }
        }

        return newPos;
    }

    if (change == ItemSelectedHasChanged && scene()) {
        if(isSelected()) {
            m_colCurrent = getSelectColor();
//            m_selectState = 2;
        } else {
            m_colCurrent = PreferencesGui::getAccessibleQColor(PreferencesGui::normalQColor());
//            m_selectState = 0;
            dragFinished();

        }
        drawBorder();
    }

    return inherited::itemChange(change, value);
}

//! The default behaviour here only applies to views whose (X, Y) describes a position on the page.
//! Others, like QGILeaderLine whose (X, Y) describes a position within a view's boundary and is not
//! draggable, should override this method.
void QGIView::dragFinished()
{
    if (!viewObj) {
        return;
    }

    double currX = viewObj->X.getValue();
    double currY = viewObj->Y.getValue();
    double candidateX = Rez::appX(pos().x());
    double candidateY = Rez::appX(-pos().y());
    bool setX = false;
    bool setY = false;

    const double tolerance = 0.001;  // mm
    if (!DrawUtil::fpCompare(currX, candidateX, tolerance)) {
        setX = true;
    }
    if (!DrawUtil::fpCompare(currY, candidateY, tolerance)) {
        setY = true;
    }

    if (!setX && !setY) {
        return;
    }

    // a step open (the drag's, an edit's): the write joins it.
    // getTransactionID(true) is no test for one: with none open it names
    // the newest undo step, and the write went into no step at all
    int open = 0;
    App::GetApplication().getActiveTransaction(&open, viewObj->getDocument());
    bool ownTransaction = (open == 0);

    if (ownTransaction) {
        Gui::Command::openCommand("Drag view");
    }
    // tell the feature that we have moved
    Gui::ViewProvider *vp = getViewProvider(viewObj);
    if (vp && !vp->isRestoring()) {
        if (setX) {
            Gui::Command::doCommand(Gui::Command::Doc, "App.ActiveDocument.%s.X = %f",
                                viewObj->getNameInDocument(), candidateX);
        }
        if (setY) {
            Gui::Command::doCommand(Gui::Command::Doc, "App.ActiveDocument.%s.Y = %f",
                                viewObj->getNameInDocument(), candidateY);
        }
    }
    if (ownTransaction) {
        Gui::Command::commitCommand();
    }
}

//! Align this view with another while it is dragged (a port of upstream's
//! QGIView::snapPosition, 45332a275c): when the smaller of its horizontal
//! and vertical distances to another view's place is within the View
//! Snapping Factor of that view's size, that coordinate becomes the other
//! view's. With several views in reach the nearest wins, a tie going to the
//! name first in order -- upstream takes the first in the scene's order,
//! which is the order the views happened to enter the page, so which one
//! won changed from run to run. A projection group's own views, and a
//! view's own group, are never candidates (703). newPosition is in this
//! item's parent's coordinates: the scene's, or a projection group's.
void QGIView::snapPosition(QPointF& newPosition)
{
    if (!TechDraw::TechDrawParams::getSnapViews()) {
        return;
    }
    TechDraw::DrawView* feature = getViewObject();
    if (!feature || !feature->snapsToPosition()) {
        return;
    }
    auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(feature);
    if (dvp && !dvp->hasGeometry()) {
        // too early: its lines are not made yet
        return;
    }
    ViewProviderPage* vpPage = getViewProviderPage(feature);
    QGSPage* scenePage = vpPage ? vpPage->getQGSPage() : nullptr;
    if (!scenePage) {
        return;
    }

    if (auto section = dynamic_cast<TechDraw::DrawViewSection*>(feature)) {
        snapSectionView(section, newPosition);
        return;
    }

    QPointF newScenePos = newPosition;
    if (parentItem()) {
        newScenePos = parentItem()->mapToScene(newPosition);
    }

    double snapFactor = TechDraw::TechDrawParams::getSnapLimitFactor();
    bool found = false;
    double bestError = 0.0;
    std::string bestName;
    QPointF best;
    for (QGIView* view : scenePage->getViews()) {
        // nor a view of its own group, or its group (703): they move with
        // it, so the drag would snap to where it already is
        if (view == this || isAncestorOf(view) || view->isAncestorOf(this)) {
            continue;
        }
        QPointF viewScenePos = view->scenePos();
        auto viewDvp = dynamic_cast<TechDraw::DrawViewPart*>(view->getViewObject());
        if (viewDvp && isProjGroupItem(viewDvp)) {
            viewScenePos = DrawUtil::toQPointF(projItemPagePos(viewDvp));
            viewScenePos = DrawUtil::invertY(Rez::guiX(viewScenePos));
        }

        double xwindow = view->boundingRect().width() * snapFactor;
        double ywindow = view->boundingRect().height() * snapFactor;
        double xerror = std::fabs(newScenePos.x() - viewScenePos.x());
        double yerror = std::fabs(newScenePos.y() - viewScenePos.y());

        // the smaller of the two errors decides, if within its window
        QPointF candidate = newScenePos;
        double error = 0.0;
        if (xerror <= yerror && xerror <= xwindow) {
            candidate.setX(viewScenePos.x());
            error = xerror;
        }
        else if (yerror < xerror && yerror <= ywindow) {
            candidate.setY(viewScenePos.y());
            error = yerror;
        }
        else {
            continue;
        }
        TechDraw::DrawView* other = view->getViewObject();
        const char* name = other ? other->getNameInDocument() : nullptr;
        std::string viewName = name ? name : "";
        if (!found || error < bestError || (error == bestError && viewName < bestName)) {
            found = true;
            bestError = error;
            bestName = std::move(viewName);
            best = candidate;
        }
    }
    if (found) {
        newPosition = parentItem() ? parentItem()->mapFromScene(best) : best;
    }
}

//! Snap a section view onto its base view's line (a port of upstream's
//! QGIView::snapSectionView, e852052df8): the section's own section origin
//! lands on the line through the base view's section origin along the
//! arrows, when within the View Snapping Factor of the base view's size
//! along that line, and only on the arrows' side. Positions are in Qt's
//! inverted Y; a section view is never in a projection group, so its
//! position is the scene's.
void QGIView::snapSectionView(const TechDraw::DrawViewSection* sectionView,
                              QPointF& newPosition)
{
    TechDraw::DrawViewPart* baseView = sectionView->getBaseDVP();
    if (!baseView) {
        return;
    }

    Base::Vector3d arrowDirection = sectionView->SectionNormal.getValue() * -1;
    Base::Vector3d arrowDirectionOnBase = baseView->projectPoint(arrowDirection, false);
    if (arrowDirectionOnBase.Length() < Precision::Confusion()) {
        return;
    }
    arrowDirectionOnBase.Normalize();
    double baseSize = Rez::guiX(baseView->getSizeAlongVector(arrowDirectionOnBase));
    double snapDist = baseSize * getScale() * TechDraw::TechDrawParams::getSnapLimitFactor();

    // the section origin on the base view, on the page
    Base::Vector3d baseScenePos {baseView->X.getValue(), baseView->Y.getValue(), 0};
    if (isProjGroupItem(baseView)) {
        baseScenePos = projItemPagePos(baseView);
    }
    Base::Vector3d sectionOrg3d = sectionView->SectionOrigin.getValue();
    Base::Vector3d baseShapeCenter = baseView->projectPoint(baseView->getCurrentCentroid(), false);
    Base::Vector3d baseSectionOrg = baseView->projectPoint(sectionOrg3d, false);
    Base::Vector3d baseSOScenePos =
        baseScenePos + (baseSectionOrg - baseShapeCenter) * baseView->getScale();

    // the section origin's offset from the section view's own origin
    Base::Vector3d sectionCutCenter = sectionView->projectPoint(sectionView->getCutCentroid(), false);
    Base::Vector3d sectionSectionOrg = sectionView->projectPoint(sectionOrg3d, false);
    Base::Vector3d sectionSOOffset = (sectionSectionOrg - sectionCutCenter) * sectionView->getScale();
    sectionSOOffset.RotateZ(Base::toRadians(sectionView->Rotation.getValue()));

    // from here on in scene units
    sectionSOOffset = Rez::guiX(sectionSOOffset);
    baseSOScenePos = Rez::guiX(baseSOScenePos);

    Base::Vector3d newSOPosition =
        DrawUtil::invertY(DrawUtil::toVector3d(newPosition)) + sectionSOOffset;
    Base::Vector3d actualAlignmentVector = newSOPosition - baseSOScenePos;
    actualAlignmentVector.Normalize();
    // behind the arrows: no snap
    if (arrowDirectionOnBase.Dot(actualAlignmentVector) <= 0) {
        return;
    }

    Base::Vector3d pointOnArrowLine = newSOPosition.Perpendicular(baseSOScenePos, arrowDirectionOnBase);
    Base::Vector3d errorVector = pointOnArrowLine - newSOPosition;
    if (errorVector.Length() < snapDist) {
        Base::Vector3d netPosition = DrawUtil::invertY(pointOnArrowLine - sectionSOOffset);
        newPosition = DrawUtil::toQPointF(netPosition);
    }
}

//! true if the view is one of a projection group's
bool QGIView::isProjGroupItem(TechDraw::DrawViewPart* item)
{
    auto dpgi = dynamic_cast<TechDraw::DrawProjGroupItem*>(item);
    return dpgi && dpgi->getPGroup();
}

//! a projection group item's place on the page: its group's plus its own
Base::Vector3d QGIView::projItemPagePos(TechDraw::DrawViewPart* item)
{
    auto dpgi = dynamic_cast<TechDraw::DrawProjGroupItem*>(item);
    TechDraw::DrawProjGroup* group = dpgi ? dpgi->getPGroup() : nullptr;
    if (!group) {
        return Base::Vector3d(0, 0, 0);
    }
    return Base::Vector3d(group->X.getValue() + dpgi->X.getValue(),
                          group->Y.getValue() + dpgi->Y.getValue(), 0);
}

void QGIView::mousePressEvent(QGraphicsSceneMouseEvent * event)
{
//    Base::Console().Message("QGIV::mousePressEvent() - %s\n", getViewName());
    Qt::KeyboardModifiers originalModifiers = event->modifiers();
    if (event->button()&Qt::LeftButton) {
        m_multiselectActivated = false;
        // a drag whose release never came here
        closeDragStep();
    }

    if (event->button() == Qt::LeftButton && PreferencesGui::multiSelection()) {
        std::vector<Gui::SelectionObject> selection = Gui::Selection().getSelectionEx();
        if (selection.size() == 1
            && selection.front().getObject() == getViewObject()
            && selection.front().hasSubNames()) {

            m_multiselectActivated = true;
            event->setModifiers(originalModifiers | Qt::ControlModifier);
        }
    }

    inherited::mousePressEvent(event);

    event->setModifiers(originalModifiers);
}

void QGIView::mouseMoveEvent(QGraphicsSceneMouseEvent * event)
{
    // The move below moves this view and every selected one, each writing
    // its X/Y (itemChange): the step goes first
    if ((event->buttons() & Qt::LeftButton) && (flags() & QGraphicsItem::ItemIsMovable)) {
        if (!m_dragToken) {
            beginDragAbort();
        }
        openDragStep();
    }
    // a view dragged alone snaps into line with others, unless the free key
    // is held; views moved together keep their places to each other
    m_snapDrag = (event->buttons() & Qt::LeftButton) && m_dragStarts.size() == 1;
    m_snapFree = PageSnap::isFree(event->modifiers());
    inherited::mouseMoveEvent(event);
    m_snapDrag = false;
}

QGIView::~QGIView()
{
    // a drag still registered calls back into this view no more
    Gui::DragAbort::end(m_dragToken);
}

void QGIView::beginDragAbort()
{
    // what the move about to come moves: this view and every selected one
    m_dragStarts.clear();
    std::vector<QGIView*> moved {this};
    if (scene()) {
        for (QGraphicsItem* item : scene()->selectedItems()) {
            auto view = dynamic_cast<QGIView*>(item);
            if (view && view != this && (view->flags() & QGraphicsItem::ItemIsMovable)) {
                moved.push_back(view);
            }
        }
    }
    for (QGIView* view : moved) {
        DragStart start;
        start.item = view;
        start.pos = view->pos();
        if (auto obj = view->getViewObject()) {
            start.x = obj->X.getValue();
            start.y = obj->Y.getValue();
            start.touched = obj->isTouched();
        }
        m_dragStarts.push_back(start);
    }
    m_dragDocModified = true;
    if (viewObj) {
        if (auto gdoc = Gui::Application::Instance->getDocument(viewObj->getDocument())) {
            m_dragDocModified = gdoc->isModified();
        }
    }
    Gui::DragAbort::Drag drag;
    drag.button = Qt::LeftButton;
    drag.abort = [this] { abortDrag(); };
    drag.name = "Drag view";
    drag.owner = this;
    m_dragToken = Gui::DragAbort::begin(std::move(drag));
}

//! Esc or another mouse button during the drag: the drag's step aborted,
//! which takes back every X/Y the moves wrote; every moved view back where
//! it was at the press and its X/Y as then (one inside an edit's step,
//! which is not the drag's to abort); a recompute mark the drag alone made
//! purged -- one there before the press stays, as the Sketcher label's
//! abort does -- and the document's modified flag as at the press; the
//! mouse let go of. The release that would have committed it is taken by
//! Gui::DragAbort.
void QGIView::abortDrag()
{
    m_dragToken = 0;
    int step = m_dragStep;
    m_dragStep = 0;
    bool aborted = false;
    if (step) {
        int open = 0;
        App::GetApplication().getActiveTransaction(&open, viewObj ? viewObj->getDocument() : nullptr);
        if (open == step) {
            App::GetApplication().closeActiveTransaction(true, step);
            aborted = true;
        }
    }
    std::vector<DragStart> starts;
    starts.swap(m_dragStarts);
    for (const DragStart& start : starts) {
        if (!start.item) {
            continue;
        }
        TechDraw::DrawView* obj = start.item->getViewObject();
        if (obj) {
            // the data first: the item's move below writes what is there
            obj->setPosition(start.x, start.y, true);
        }
        start.item->setPos(start.pos);
        if (obj && !start.touched && obj->isTouched()) {
            obj->purgeTouched();
        }
    }
    // the drag's own step taken back, nothing of it is left: the document
    // as it was at the press, unmodified if it was
    if (aborted && !m_dragDocModified && viewObj) {
        if (auto gdoc = Gui::Application::Instance->getDocument(viewObj->getDocument())) {
            gdoc->setModified(false);
        }
    }
    if (scene()) {
        if (QGraphicsItem* grabber = scene()->mouseGrabberItem()) {
            grabber->ungrabMouse();
        }
        forgetQtMove(scene());
    }
}

namespace {
/// An item that is nothing on the page: Qt's own handling of a release, and
/// nothing else
class ReleaseOnly : public QGraphicsRectItem
{
public:
    void release(QGraphicsSceneMouseEvent *event) { QGraphicsItem::mouseReleaseEvent(event); }
};
}

void QGIView::forgetQtMove(QGraphicsScene *scene)
{
    // Qt keeps where each item it moves stood when its move began, from the
    // first move to the release, which is where it forgets them. An aborted
    // drag's release is taken by Gui::DragAbort, so Qt went on keeping the
    // line's, and the next drag -- an end mark's -- was not added: Qt moved
    // the mark from (0, 0), and the turn worked out from it came out a quarter
    // turn (register 669); a view's next drag, after a view's aborted one,
    // moved it from the sheet's corner (register 674). A release of Qt's
    // own, on an item that is nothing here, makes it forget.
    if (!scene) {
        return;
    }
    ReleaseOnly helper;
    scene->addItem(&helper);
    QGraphicsSceneMouseEvent release(QEvent::GraphicsSceneMouseRelease);
    release.setButton(Qt::LeftButton);
    release.setButtons(Qt::NoButton);
    helper.release(&release);
    scene->removeItem(&helper);
}

void QGIView::openDragStep()
{
    if (m_dragStep || !viewObj || !viewObj->getDocument()) {
        return;
    }
    App::Document* doc = viewObj->getDocument();
    int open = 0;
    App::GetApplication().getActiveTransaction(&open, doc);
    if (open) {
        return;
    }
    m_dragStep = App::GetApplication().setActiveTransaction("Drag view", false, doc);
}

void QGIView::closeDragStep()
{
    // the drag is over: Esc no longer aborts it
    Gui::DragAbort::end(m_dragToken);
    m_dragToken = 0;
    m_dragStarts.clear();
    if (!m_dragStep) {
        return;
    }
    int step = m_dragStep;
    m_dragStep = 0;
    int open = 0;
    App::GetApplication().getActiveTransaction(&open, viewObj ? viewObj->getDocument() : nullptr);
    if (open == step) {
        App::GetApplication().closeActiveTransaction(false, step);
    }
}

void QGIView::mouseReleaseEvent(QGraphicsSceneMouseEvent * event)
{
//    Base::Console().Message("QGIV::mouseReleaseEvent() - %s\n", getViewName());
    Qt::KeyboardModifiers originalModifiers = event->modifiers();
    if ((event->button()&Qt::LeftButton) && m_multiselectActivated) {
        if (PreferencesGui::multiSelection()) {
            event->setModifiers(originalModifiers | Qt::ControlModifier);
        }

        m_multiselectActivated = false;
    }

    dragFinished();
    closeDragStep();
    inherited::mouseReleaseEvent(event);

    event->setModifiers(originalModifiers);
}

void QGIView::hoverEnterEvent(QGraphicsSceneHoverEvent *event)
{
    // an item inside it, an edge, is entered after it and named over it
    preselectItem(this, event->scenePos());
    setPreselect(true);
    inherited::hoverEnterEvent(event);
}

void QGIView::setPreselect(bool enable)
{
    if (enable == m_hasHover)
        return;
    m_hasHover = enable;
    if (enable) {
        m_colCurrent = getPreColor();
    }
    else {
        // TODO don't like this but only solution at the minute (MLP)
        if (isSelected()) {
            m_colCurrent = getSelectColor();
        } else {
            m_colCurrent = PreferencesGui::getAccessibleQColor(PreferencesGui::normalQColor());
        }
    }
    m_caption->setDefaultTextColor(m_colCurrent);
    m_label->setDefaultTextColor(m_colCurrent);
    m_decorPen.setColor(m_colCurrent);
    m_border->setPen(m_decorPen);
    update();
}

void QGIView::hoverLeaveEvent(QGraphicsSceneHoverEvent *event)
{
    unpreselectItem(this);
    setPreselect(false);
    inherited::hoverLeaveEvent(event);
}

//sets position in /Gui(graphics), not /App
void QGIView::setPosition(qreal xPos, qreal yPos)
{
//    Base::Console().Message("QGIV::setPosition(%.3f, %.3f) (gui)\n", x, y);
    double newX = xPos;
    double newY = -yPos;
    double oldX = pos().x();
    double oldY = pos().y();

    if (TechDraw::DrawUtil::fpCompare(newX, oldX) &&
        TechDraw::DrawUtil::fpCompare(newY, oldY)) {
        return;
    } else {
        setPos(newX, newY);
    }
}

QGIViewClip* QGIView::getClipGroup()
{
    if (!getViewObject()->isInClip()) {
        return nullptr;
    }

    auto parentClip( dynamic_cast<QGCustomClip*>( parentItem() ) );
    if (!parentClip) return nullptr;

    auto parentView( dynamic_cast<QGIViewClip*>( parentClip->parentItem() ) );
    return parentView;
}

void QGIView::updateView(bool forceUpdate)
{
//    Base::Console().Message("QGIV::updateView() - %s\n", getViewObject()->getNameInDocument());
    dropOpaqueMask();

    //allow/prevent dragging
    if (getViewObject()->isLocked()) {
        setFlag(QGraphicsItem::ItemIsMovable, false);
    } else {
        setFlag(QGraphicsItem::ItemIsMovable, true);
    }

    if (getViewObject() && forceUpdate) {
        setPosition(Rez::guiX(getViewObject()->X.getValue()),
                    Rez::guiX(getViewObject()->Y.getValue()));
    }

    double appRotation = getViewObject()->Rotation.getValue();
    double guiRotation = rotation();
    if (!TechDraw::DrawUtil::fpCompare(appRotation, guiRotation)) {
        rotateView();
    }

    QGIView::draw();
}

//QGIVP derived classes do not need a rotate view method as rotation is handled on App side.
void QGIView::rotateView()
{
//NOTE: QPainterPaths have to be rotated individually. This transform handles Rotation for everything else.
//Scale is handled in GeometryObject for DVP & descendents
//Objects not descended from DVP must setScale for themselves
//note that setTransform(, ,rotation, ,) is not the same as setRotation!!!
    double rot = getViewObject()->Rotation.getValue();
    QPointF centre = boundingRect().center();
    setTransform(QTransform().translate(centre.x(), centre.y()).rotate(-rot).translate(-centre.x(), -centre.y()));
}

double QGIView::getScale()
{
    TechDraw::DrawView* feat = getViewObject();
    if (!feat) {
        return 1.0;
    }
    return feat->getScale();
}
const char * QGIView::getViewName() const
{
    return viewName.c_str();
}
const std::string QGIView::getViewNameAsString() const
{
    return viewName;
}


TechDraw::DrawView * QGIView::getViewObject() const
{
    return viewObj;
}

void QGIView::setViewFeature(TechDraw::DrawView *obj)
{
    if (!obj)
        return;

    viewObj = obj;
    viewName = obj->getNameInDocument();

    //mark the actual QGraphicsItem so we can check what's in the scene later
    setData(0, QString::fromUtf8("QGIV"));
    setData(1, QString::fromUtf8(obj->getNameInDocument()));
}

void QGIView::toggleCache(bool state)
{
    // temp for devl. chaching was hiding problems WF
    //setCacheMode((state)? NoCache : NoCache);
    Q_UNUSED(state);
    setCacheMode(NoCache);
}

void QGIView::draw()
{
//    Base::Console().Message("QGIV::draw()\n");
    dropOpaqueMask();
    double xFeat, yFeat;
    if (getViewObject()) {
        xFeat = Rez::guiX(getViewObject()->X.getValue());
        yFeat = Rez::guiX(getViewObject()->Y.getValue());
        if (!getViewObject()->LockPosition.getValue()) {
            setPosition(xFeat, yFeat);
        }
    }
    if (isVisible()) {
        drawBorder();
        show();
    } else {
        hide();
    }
}

void QGIView::drawCaption()
{
//    Base::Console().Message("QGIV::drawCaption()\n");
    prepareGeometryChange();
    QRectF displayArea = customChildrenBoundingRect();
    m_caption->setDefaultTextColor(m_colCurrent);
    m_font.setFamily(Preferences::labelFontQString());
    int fontSize = exactFontSize(Preferences::labelFont(),
                                 Preferences::labelFontSizeMM());
    m_font.setPixelSize(fontSize);
    m_caption->setFont(m_font);
    QString captionStr = QString::fromUtf8(getViewObject()->Caption.getValue());
    m_caption->setPlainText(captionStr);
    QRectF captionArea = m_caption->boundingRect();
    QPointF displayCenter = displayArea.center();
    m_caption->setX(displayCenter.x() - captionArea.width()/2.);
    double labelHeight = (1 - labelCaptionFudge) * m_label->boundingRect().height();
    auto vp = static_cast<ViewProviderDrawingView*>(getViewProvider(getViewObject()));
    if (getFrameState() || vp->KeepLabel.getValue()) {            //place below label if label visible
        m_caption->setY(displayArea.bottom() + labelHeight);
    } else {
        m_caption->setY(displayArea.bottom() + labelCaptionFudge * Preferences::labelFontSizeMM());
    }
    m_caption->show();
}

void QGIView::drawBorder()
{
//    Base::Console().Message("QGIV::drawBorder() - %s\n", getViewName());
    auto feat = getViewObject();
    if (!feat)
        return;

    drawCaption();   //always draw caption
    m_regionValid = false;

    auto vp = static_cast<ViewProviderDrawingView*>(getViewProvider(getViewObject()));
    if (!getFrameState() && !vp->KeepLabel.getValue()) {
         m_label->hide();
         m_border->hide();
         m_lock->hide();
        if (picksByContent()) {
            // Qt asks what is picked at a point only of an item whose bounding
            // rectangle the point is in, and that is the frame's: hidden from the
            // start and never laid out, it is a dot, and the content was not
            // picked at all (961)
            prepareGeometryChange();
            m_border->setRect(customChildrenBoundingRect().adjusted(-2, -2, 2, 2));
            m_border->setPos(0., 0.);
        }
        return;
    }

    m_label->hide();
    m_border->hide();
    m_lock->hide();

    m_label->setDefaultTextColor(m_colCurrent);
    m_font.setFamily(Preferences::labelFontQString());
    int fontSize = exactFontSize(Preferences::labelFont(),
                                 Preferences::labelFontSizeMM());
    m_font.setPixelSize(fontSize);
    m_label->setFont(m_font);

    QString labelStr = QString::fromStdString( getViewObject()->Label.getValue() );
    m_label->setPlainText(labelStr);
    QRectF labelArea = m_label->boundingRect();                //m_label coords
    double labelWidth = m_label->boundingRect().width();
    double labelHeight = (1 - labelCaptionFudge) * m_label->boundingRect().height();

    QBrush b(Qt::NoBrush);
    m_border->setBrush(b);
    m_decorPen.setColor(m_colCurrent);
    m_border->setPen(m_decorPen);

    QRectF displayArea = customChildrenBoundingRect();
    double displayWidth = displayArea.width();
    double displayHeight = displayArea.height();
    QPointF displayCenter = displayArea.center();
    m_label->setX(displayCenter.x() - labelArea.width()/2.);
    m_label->setY(displayArea.bottom());

    double frameWidth = displayWidth;
    if (labelWidth > displayWidth) {
        frameWidth = labelWidth;
    }
    double frameHeight = labelHeight + displayHeight;

    QRectF frameArea = QRectF(displayCenter.x() - frameWidth/2.,
                              displayArea.top(),
                              frameWidth,
                              frameHeight);

    double lockX = frameArea.left();
    double lockY = frameArea.bottom() - m_lockHeight;
    if (feat->isLocked() &&
        feat->showLock()) {
        m_lock->setZValue(ZVALUE::LOCK);
        m_lock->setPos(lockX, lockY);
        m_lock->show();
    } else {
        m_lock->hide();
    }

    prepareGeometryChange();
    m_border->setRect(frameArea.adjusted(-2, -2, 2,2));
    m_border->setPos(0., 0.);

    m_label->show();
    if (getFrameState()) {
        m_border->show();
    }
}

void QGIView::paint(QPainter *painter, const QStyleOptionGraphicsItem *option, QWidget *widget)
{
    QStyleOptionGraphicsItem myOption(*option);
    myOption.state &= ~QStyle::State_Selected;

//    painter->setPen(Qt::red);
//    painter->drawRect(boundingRect());          //good for debugging

    inherited::paint(painter, &myOption, widget);
}

// What an item takes on the paper, in its own coordinates. An edge or a
// vertex without its pick band, which is in screen pixels and follows the
// zoom; a decoration (a section line, a centre line), whose box is its
// children's, as the edges it is made of -- all of them, as Qt's
// childrenBoundingRect has them; anything else as its box.
static QRectF paperRect(const QGraphicsItem* item)
{
    if (auto prim = dynamic_cast<const QGIPrimPath*>(item)) {
        return prim->frameRect();
    }
    // a balloon's box is now its label, lines and arrow, with their pick
    // band (602); the frame takes what it took before, a view's own box
    if (auto balloon = dynamic_cast<const QGIViewBalloon*>(item)) {
        return balloon->QGIView::boundingRect();
    }
    if (dynamic_cast<const QGIDecoration*>(item)) {
        QRectF result;
        for (auto child : item->childItems()) {
            result = result.united(child->mapRectToParent(paperRect(child)));
        }
        return result;
    }
    return item->boundingRect();
}

QRectF QGIView::customChildrenBoundingRect() const
{
    QList<QGraphicsItem*> children = childItems();
    // exceptions not to be included in determining the frame rectangle
    int dimItemType = QGraphicsItem::UserType + 106;  // TODO: Get magic number from include by name
    int borderItemType = QGraphicsItem::UserType + 136;  // TODO: Magic number warning
    int labelItemType = QGraphicsItem::UserType + 135;  // TODO: Magic number warning
    int captionItemType = QGraphicsItem::UserType + 180;  // TODO: Magic number warning
    int leaderItemType = QGraphicsItem::UserType + 232;  // TODO: Magic number warning
    int textLeaderItemType = QGraphicsItem::UserType + 233;  // TODO: Magic number warning
    int editablePathItemType = QGraphicsItem::UserType + 301;  // TODO: Magic number warning
    int movableTextItemType = QGraphicsItem::UserType + 300;
    int weldingSymbolItemType = QGraphicsItem::UserType + 340;
    int centerMarkItemType = QGraphicsItem::UserType + 171;
    QRectF result;
    for (auto& child : children) {
        if (!child->isVisible()) {
            continue;
        }
        if ( (child->type() != dimItemType) &&
             (child->type() != leaderItemType) &&
             (child->type() != textLeaderItemType) &&
             (child->type() != editablePathItemType) &&
             (child->type() != movableTextItemType) &&
             (child->type() != borderItemType) &&
             (child->type() != labelItemType)  &&
             (child->type() != weldingSymbolItemType)  &&
             (child->type() != captionItemType)  &&
             (child->type() != centerMarkItemType)) {
            // the frame takes what the child takes on the paper, the same at
            // any zoom
            QRectF childRect = mapFromItem(child, paperRect(child)).boundingRect();
            result = result.united(childRect);
        }
    }
    return result;
}

QRectF QGIView::boundingRect() const
{
    return m_border->rect().adjusted(-2., -2., 2., 2.);     //allow for border line width  //TODO: fiddle brect if border off?
}

QPainterPath QGIView::shape() const
{
    if (!passesClicks()) {
        return inherited::shape();
    }
    // A band along the frame's line, 2 mm on the page, while the frame is
    // shown: "hidden frame shouldn't register click" (the reporter,
    // docs/HandsOnQueue.md entry 155)
    QPainterPath path;
    path.setFillRule(Qt::WindingFill);
    if (m_border->isVisible()) {
        QPainterPath frame;
        frame.addRect(m_border->rect());
        QPainterPathStroker stroker;
        stroker.setWidth(Rez::guiX(2.0));
        path.addPath(stroker.createStroke(frame));
    }
    // One with no text shows nothing: a rich annotation's label, never filled
    for (QGraphicsTextItem* item : {static_cast<QGraphicsTextItem*>(m_label),
                                    static_cast<QGraphicsTextItem*>(m_caption)}) {
        if (item && item->isVisible() && !item->toPlainText().isEmpty()) {
            path.addRect(mapFromItem(item, item->boundingRect()).boundingRect());
        }
    }
    // Nothing shown to click -- the frame hidden, no label: no shape at all.
    // setFillRule() above gave the path its one starting element, a point at
    // the origin; Qt does not take such a path for empty, and its hit test
    // treats a one-element path as a point (QPainterPath::intersects), so a
    // click on the view's origin selected the whole view.
    if (path.isEmpty()) {
        return {};
    }
    return path;
}

bool QGIView::contains(const QPointF& point) const
{
    if (!passesClicks()) {
        return inherited::contains(point);
    }
    if (shape().contains(point)) {
        return true;
    }
    return picksByContent() && opaqueAt(point);
}

bool QGIView::collidesWithPath(const QPainterPath& path, Qt::ItemSelectionMode mode) const
{
    if (inherited::collidesWithPath(path, mode)) {
        return true;
    }
    if (!passesClicks() || !picksByContent()) {
        return false;
    }
    // A point is asked as one pixel of the screen, whatever that is on the
    // page at this zoom (up to 1.42 of it across in a turned view); a rubber
    // band is larger, and keeps to shape()
    const QRectF area = path.controlPointRect();
    const double most = 1.5 * pixelOnPage();
    if (area.width() > most || area.height() > most) {
        return false;
    }
    return opaqueAt(area.center());
}

double QGIView::pixelOnPage() const
{
    auto page = dynamic_cast<QGSPage*>(scene());
    return page ? page->pixelSize() : 1.0;
}

namespace {
// Paint an item and what is under it as the page would, onto the mask:
// where it leaves the image clear nothing is drawn
void paintForMask(QPainter& painter, QGraphicsItem* item, const QGraphicsItem* top,
                  const QTransform& toMask)
{
    if (!item->isVisible()) {
        return;
    }
    painter.save();
    painter.setTransform(item->itemTransform(top) * toMask);
    QStyleOptionGraphicsItem option;
    option.exposedRect = item->boundingRect();
    item->paint(&painter, &option, nullptr);
    if (item->flags() & QGraphicsItem::ItemClipsChildrenToShape) {
        painter.setClipPath(item->shape(), Qt::IntersectClip);
    }
    for (QGraphicsItem* child : item->childItems()) {
        paintForMask(painter, child, top, toMask);
    }
    painter.restore();
}
}

bool QGIView::opaqueAt(const QPointF& point) const
{
    // The view's own decorations are picked by shape(); the rest is its
    // content
    const QGraphicsItem* skip[] = {m_border, m_label, m_caption, m_lock};
    auto skipped = [&skip](const QGraphicsItem* item) {
        return std::find(std::begin(skip), std::end(skip), item) != std::end(skip);
    };
    if (m_opaqueMask.isNull()) {
        QRectF area;
        for (QGraphicsItem* child : childItems()) {
            if (child->isVisible() && !skipped(child)) {
                area |= child->mapRectToParent(child->boundingRect()
                                               | child->childrenBoundingRect());
            }
        }
        if (area.isEmpty()) {
            return false;
        }
        // a pixel a tenth of a millimetre, the page's own unit, at most
        // 2048 along the longer side
        m_opaqueScale = std::min(1.0, 2048.0 / std::max(area.width(), area.height()));
        m_opaqueMap = QTransform::fromTranslate(-area.left(), -area.top())
            * QTransform::fromScale(m_opaqueScale, m_opaqueScale);
        QImage mask(int(std::ceil(area.width() * m_opaqueScale)) + 1,
                    int(std::ceil(area.height() * m_opaqueScale)) + 1,
                    QImage::Format_ARGB32_Premultiplied);
        mask.fill(Qt::transparent);
        QPainter painter(&mask);
        painter.setRenderHint(QPainter::Antialiasing);
        for (QGraphicsItem* child : childItems()) {
            if (!skipped(child)) {
                paintForMask(painter, child, this, m_opaqueMap);
            }
        }
        painter.end();
        m_opaqueMask = mask;
    }
    // what is drawn within half a millimetre: thin lines and text are hard
    // to hit on the pixel. Zoomed out, a pixel of the screen is more than
    // that: no less than two then, or a line runs between two of them -- and Qt's
    // scene looks a pixel off where it rounds the pointer's place on a screen
    // scaled to 200%
    const QPointF at = m_opaqueMap.map(point);
    const double around = std::max(Rez::guiX(0.5), 2.0 * pixelOnPage());
    const int reach = int(std::ceil(around * m_opaqueScale));
    const int x0 = int(std::floor(at.x()));
    const int y0 = int(std::floor(at.y()));
    for (int y = std::max(0, y0 - reach); y <= std::min(m_opaqueMask.height() - 1, y0 + reach); ++y) {
        const auto* line = reinterpret_cast<const QRgb*>(m_opaqueMask.constScanLine(y));
        for (int x = std::max(0, x0 - reach); x <= std::min(m_opaqueMask.width() - 1, x0 + reach); ++x) {
            if (qAlpha(line[x]) > 24) {
                return true;
            }
        }
    }
    return false;
}

QGIView* QGIView::getQGIVByName(std::string name)
{
    QList<QGraphicsItem*> qgItems = scene()->items();
    QList<QGraphicsItem*>::iterator it = qgItems.begin();
    for (; it != qgItems.end(); it++) {
        QGIView* qv = dynamic_cast<QGIView*>((*it));
        if (qv) {
            std::string qvName = qv->getViewNameAsString();
            if (name == qvName) {
                return (qv);
            }
        }
    }
    return nullptr;
}

/* static */
Gui::ViewProvider* QGIView::getViewProvider(App::DocumentObject* obj)
{
    if (obj) {
        Gui::Document* guiDoc = Gui::Application::Instance->getDocument(obj->getDocument());
        return guiDoc->getViewProvider(obj);
    }
    return nullptr;
}

MDIViewPage* QGIView::getMDIViewPage() const
{
    if (!getViewObject()) {
        return nullptr;
    }
    ViewProviderPage* vpp = getViewProviderPage(getViewObject());
    if (vpp) {
        return vpp->getMDIViewPage();
    }
    return nullptr;
}

ViewProviderPage* QGIView::getViewProviderPage(TechDraw::DrawView* dView)
{
    if (!dView)  {
        return nullptr;
    }
    TechDraw::DrawPage* page = dView->findParentPage();
    if (!page) {
        return nullptr;
    }

    Gui::Document* activeGui = Gui::Application::Instance->getDocument(page->getDocument());
    if (!activeGui) {
        return nullptr;
    }

    return dynamic_cast<ViewProviderPage*>(activeGui->getViewProvider(page));
}

//remove a child of this from scene while keeping scene indexes valid
void QGIView::removeChild(QGIView* child)
{
    if (child && (child->parentItem() == this) ) {
        prepareGeometryChange();
        scene()->removeItem(child);
    }
}

namespace
{
bool frameHeld(TechDraw::DrawView* dv);
}

bool QGIView::getFrameState()
{
    return frameStateOf(getViewObject());
}

bool QGIView::frameStateOf(TechDraw::DrawView* dv)
{
    if (!dv) return true;

    TechDraw::DrawPage* page = dv->findParentPage();
    if (!page) return true;

    Gui::Document* activeGui = Gui::Application::Instance->getDocument(page->getDocument());
    Gui::ViewProvider* vp = activeGui->getViewProvider(page);
    ViewProviderPage* vpp = dynamic_cast<ViewProviderPage*>(vp);
    if (!vpp) return true;

    if (vpp->getFrameState() || frameHeld(dv)) {
        return true;
    }
    // Frames hidden: a view shows its frame, and its label, while anything
    // of it is selected, and can be dragged by it then (docs/HandsOnQueue.md
    // entry 155, the reporter 2026-10-16: "it still shows the frame if
    // anything in the view is selected. so once it's shown, it can be
    // dragged"; "label shows with frame. no hover"). Only that view: a
    // projection group's other views keep theirs hidden (entry 204, the user
    // 2026-10-21: "I want only the the owner view show its frame"; "there is
    // no group frame")
    return selectionInside(dv);
}

bool QGIView::dotsShownOf(TechDraw::DrawView* dv)
{
    return frameStateOf(dv) || isAimed(dv);
}

QRectF QGIView::region() const
{
    if (!m_regionValid) {
        // the content, and every vertex dot shown or not -- the region must
        // not shrink as they hide -- with the margin the frame is drawn at
        QRectF area = customChildrenBoundingRect();
        for (QGraphicsItem* child : childItems()) {
            if (child->type() == QGraphicsItem::UserType + 105) {  // QGIVertex
                area = area.united(mapFromItem(child, child->boundingRect()).boundingRect());
            }
        }
        m_region = area.adjusted(-2.0, -2.0, 2.0, 2.0);
        m_regionValid = true;
    }
    return m_region;
}

namespace
{
// the aimed view by its names: nothing to dangle when it is deleted
std::string aimedDoc;
std::string aimedObj;
}  // namespace

bool QGIView::setAimed(TechDraw::DrawView* dv)
{
    std::string doc, obj;
    if (dv && dv->isAttachedToDocument()) {
        doc = dv->getDocument()->getName();
        obj = dv->getNameInDocument();
    }
    if (doc == aimedDoc && obj == aimedObj) {
        return false;
    }
    aimedDoc = doc;
    aimedObj = obj;
    return true;
}

bool QGIView::isAimed(const TechDraw::DrawView* dv)
{
    return dv && !aimedObj.empty() && dv->isAttachedToDocument()
        && aimedObj == dv->getNameInDocument() && aimedDoc == dv->getDocument()->getName();
}

/// The view a selected object belongs to for its frame: a dimension's or a
/// balloon's view, else the object itself
static App::DocumentObject* frameOwner(App::DocumentObject* obj)
{
    if (auto dim = dynamic_cast<TechDraw::DrawViewDimension*>(obj)) {
        obj = dim->getViewPart();
    }
    else if (auto balloon = dynamic_cast<TechDraw::DrawViewBalloon*>(obj)) {
        obj = balloon->SourceView.getValue();
    }
    return obj;
}

namespace
{
/// The views whose frames are held shown (QGIView::holdFrame()), by full
/// name, with how many hold each
std::map<std::string, int>& heldFrames()
{
    static std::map<std::string, int> held;
    return held;
}

bool frameHeld(TechDraw::DrawView* dv)
{
    if (heldFrames().empty() || !dv || !dv->isAttachedToDocument()) {
        return false;
    }
    return heldFrames().count(dv->getFullName()) > 0;
}
}  // namespace

void QGIView::holdFrame(const std::string& fullName, bool on)
{
    if (fullName.empty()) {
        return;
    }
    auto& held = heldFrames();
    if (on) {
        ++held[fullName];
    }
    else {
        auto it = held.find(fullName);
        if (it == held.end()) {
            return;
        }
        if (--it->second > 0) {
            return;
        }
        held.erase(it);
    }
    // The view redrawn for it, if it is still there: its frame and label,
    // its dots and centre marks (drawBorder()), and the page renderer's
    // dots, which follow the frame (register 373)
    App::DocumentObject* obj = nullptr;
    const std::string::size_type hash = fullName.find('#');
    if (hash != std::string::npos) {
        if (App::Document* doc =
                App::GetApplication().getDocument(fullName.substr(0, hash).c_str())) {
            obj = doc->getObject(fullName.substr(hash + 1).c_str());
        }
    }
    auto dv = dynamic_cast<TechDraw::DrawView*>(obj);
    TechDraw::DrawPage* page = dv ? dv->findParentPage() : nullptr;
    Gui::Document* gdoc = page ? Gui::Application::Instance->getDocument(page->getDocument())
                               : nullptr;
    auto vpp = gdoc ? dynamic_cast<ViewProviderPage*>(gdoc->getViewProvider(page)) : nullptr;
    QGSPage* scene = vpp ? vpp->getQGSPage() : nullptr;
    if (QGIView* view = scene ? scene->findQViewForDocObj(dv) : nullptr) {
        view->drawBorder();
    }
    if (QGVPage* graphics = vpp ? vpp->getQGVPage() : nullptr) {
        graphics->vgFrameStatesChanged();
    }
}

bool QGIView::selectionInside(TechDraw::DrawView* dv)
{
    if (!dv || !dv->getDocument()) {
        return false;
    }
    App::DocumentObject* owner = frameOwner(dv);
    for (const auto& sel : Gui::Selection().getSelection(dv->getDocument()->getName(),
                                                          Gui::ResolveMode::NoResolve)) {
        if (sel.pObject && frameOwner(sel.pObject) == owner) {
            return true;
        }
    }
    return false;
}

bool QGIView::selectionNameOf(const QGraphicsItem* item, std::string& docName,
                              std::string& objName, std::string& subName)
{
    if (!item) {
        return false;
    }
    auto named = [&](const TechDraw::DrawView* obj, const std::string& sub) {
        if (!obj || !obj->isAttachedToDocument() || obj->isRemoving()) {
            return false;
        }
        docName = obj->getDocument()->getName();
        objName = obj->getNameInDocument();
        subName = sub;
        return true;
    };
    auto viewOf = [](const QGraphicsItem* child) -> const TechDraw::DrawView* {
        auto view = child ? dynamic_cast<const QGIView*>(child->parentItem()) : nullptr;
        return view ? const_cast<QGIView*>(view)->getViewObject() : nullptr;
    };
    // a part of a section line or a detail highlight -- its line, arrows,
    // letters, marks: the view it makes, which a click on it selects and a
    // double-click edits (register 608)
    for (const QGraphicsItem* at = item; at; at = at->parentItem()) {
        if (auto deco = dynamic_cast<const QGIDecoration*>(at)) {
            if (auto made = dynamic_cast<TechDraw::DrawView*>(deco->getFeature())) {
                return named(made, std::string());
            }
            break;
        }
        if (dynamic_cast<const QGIView*>(at)) {
            break;
        }
    }
    // as setTreeToSceneSelect() names what a click selected
    if (auto edge = qgraphicsitem_cast<const QGIEdge*>(item)) {
        return named(viewOf(edge), "Edge" + std::to_string(edge->getProjIndex()));
    }
    if (auto vertex = qgraphicsitem_cast<const QGIVertex*>(item)) {
        return named(viewOf(vertex), "Vertex" + std::to_string(vertex->getProjIndex()));
    }
    if (auto face = qgraphicsitem_cast<const QGIFace*>(item)) {
        return named(viewOf(face), "Face" + std::to_string(face->getProjIndex()));
    }
    if (auto label = qgraphicsitem_cast<const QGIDatumLabel*>(item)) {
        return named(viewOf(label), std::string());
    }
    if (auto view = dynamic_cast<const QGIView*>(item)) {
        return named(const_cast<QGIView*>(view)->getViewObject(), std::string());
    }
    return false;
}

namespace
{
//! set while the scene sets the preselection (QGIView::preselectingFromScene())
bool sceneIsPreselecting = false;

App::DocumentObject* live(App::DocumentObject* obj)
{
    return obj && obj->isAttachedToDocument() && !obj->isRemoving() ? obj : nullptr;
}

//! the hatch, plain or geometric, on face \a index of \a view
App::DocumentObject* hatchOf(TechDraw::DrawViewPart* view, int index)
{
    const std::string face = TechDraw::DrawUtil::makeGeomName("Face", index);
    auto onFace = [&face](const App::PropertyLinkSub& source) {
        for (const std::string& sub : source.getSubValues()) {
            if (sub == face) {
                return true;
            }
        }
        return false;
    };
    for (TechDraw::DrawHatch* hatch : view->getHatches()) {
        if (onFace(hatch->Source)) {
            return live(hatch);
        }
    }
    for (TechDraw::DrawGeomHatch* hatch : view->getGeomHatches()) {
        if (onFace(hatch->Source)) {
            return live(hatch);
        }
    }
    return nullptr;
}
}  // namespace

App::DocumentObject* QGIView::editTargetOf(const QGraphicsItem* item)
{
    if (!item) {
        return nullptr;
    }
    // a face, or what its hatch draws in it (an image, the geometric
    // hatch's lines): the face's hatch
    const QGIFace* face = nullptr;
    for (const QGraphicsItem* at = item; at && !face; at = at->parentItem()) {
        face = qgraphicsitem_cast<const QGIFace*>(at);
        if (!face && dynamic_cast<const QGIView*>(at)) {
            break;
        }
    }
    if (face) {
        auto owner = dynamic_cast<const QGIView*>(face->parentItem());
        auto view = owner ? dynamic_cast<TechDraw::DrawViewPart*>(
                                const_cast<QGIView*>(owner)->getViewObject())
                          : nullptr;
        if (view) {
            if (App::DocumentObject* hatch = hatchOf(view, face->getProjIndex())) {
                return hatch;
            }
        }
    }
    // a view's own edges and vertexes open the line's panel themselves
    // (QGIEdge), or nothing
    if ((qgraphicsitem_cast<const QGIEdge*>(item) || qgraphicsitem_cast<const QGIVertex*>(item))
        && dynamic_cast<const QGIView*>(item->parentItem())) {
        return nullptr;
    }
    for (const QGraphicsItem* at = item; at; at = at->parentItem()) {
        if (auto deco = dynamic_cast<const QGIDecoration*>(at)) {
            // a section line's arrow is clicked to flip the section: a
            // double-click there edits nothing (658, ruled over 608)
            auto line = dynamic_cast<const QGISectionLine*>(deco);
            if (line && line->isArrowPart(item)) {
                return nullptr;
            }
            // a section line or a detail highlight: the view it makes
            App::DocumentObject* made = deco->getFeature();
            if (made && (made->isDerivedFrom<TechDraw::DrawViewSection>()
                         || made->isDerivedFrom<TechDraw::DrawViewDetail>())) {
                return live(made);
            }
            continue;
        }
        auto view = dynamic_cast<const QGIView*>(at);
        if (!view) {
            continue;
        }
        // the first view up decides
        App::DocumentObject* obj = const_cast<QGIView*>(view)->getViewObject();
        if (auto groupItem = dynamic_cast<TechDraw::DrawProjGroupItem*>(obj)) {
            return live(groupItem->getPGroup());
        }
        if (obj
            && (obj->isDerivedFrom<TechDraw::DrawViewSection>()
                || obj->isDerivedFrom<TechDraw::DrawViewDetail>()
                || obj->isDerivedFrom<TechDraw::DrawLeaderLine>()
                || obj->isDerivedFrom<TechDraw::DrawWeldSymbol>()
                || obj->isDerivedFrom<TechDraw::DrawViewBalloon>())) {
            return live(obj);
        }
        return nullptr;
    }
    return nullptr;
}

bool QGIView::openEditOf(App::DocumentObject* obj)
{
    auto vp = obj ? dynamic_cast<Gui::ViewProviderDocumentObject*>(
                        Gui::Application::Instance->getViewProvider(obj))
                  : nullptr;
    return vp && vp->doubleClicked();
}

bool QGIView::preselectingFromScene()
{
    return sceneIsPreselecting;
}

void QGIView::preselectItem(const QGraphicsItem* item, const QPointF& scenePos)
{
    std::string doc, obj, sub;
    if (!selectionNameOf(item, doc, obj, sub)) {
        return;
    }
    // the page's coordinates, as the status bar gives the 3D view's
    Base::StateLocker guard(sceneIsPreselecting);
    Gui::Selection().setPreselect(doc.c_str(), obj.c_str(), sub.c_str(),
                                  float(Rez::appX(scenePos.x())), float(-Rez::appX(scenePos.y())),
                                  0.0f, Gui::SelectionChanges::MsgSource::Any, true);
}

void QGIView::unpreselectItem(const QGraphicsItem* item)
{
    std::string doc, obj, sub;
    if (!selectionNameOf(item, doc, obj, sub)) {
        return;
    }
    const Gui::SelectionChanges& current = Gui::Selection().getPreselection();
    if (current.pDocName && current.pObjectName && doc == current.pDocName
        && obj == current.pObjectName && sub == (current.pSubName ? current.pSubName : "")) {
        Base::StateLocker guard(sceneIsPreselecting);
        Gui::Selection().rmvPreselect();
    }
    // off an edge of a view, still over the view: the view is what is under
    // the mouse now
    auto parent = dynamic_cast<const QGIView*>(item->parentItem());
    if (parent && parent->isUnderMouse() && !dynamic_cast<const QGIView*>(item)) {
        preselectItem(parent, parent->mapToScene(parent->boundingRect().center()));
    }
}

void QGIView::hideFrame()
{
    m_border->hide();
    m_label->hide();
}

void QGIView::addArbitraryItem(QGraphicsItem* qgi)
{
    if (qgi) {
//        m_randomItems.push_back(qgi);
        addToGroup(qgi);
        qgi->show();
    }
}

void QGIView::setStack(int z)
{
    m_zOrder = z;
    setZValue(z);
    draw();
}

void QGIView::setStackFromVP()
{
    TechDraw::DrawView* feature = getViewObject();
    ViewProviderDrawingView* vpdv = static_cast<ViewProviderDrawingView*>
                                    (getViewProvider(feature));
    int z = vpdv->getZ();
    setStack(z);
}

QColor QGIView::prefNormalColor()
{
    return PreferencesGui::getAccessibleQColor(PreferencesGui::normalQColor());
}

QColor QGIView::getPreColor()
{
    return PreferencesGui::getAccessibleQColor(PreferencesGui::preselectQColor());
}

QColor QGIView::getSelectColor()
{
    return PreferencesGui::getAccessibleQColor(PreferencesGui::selectQColor());
}

Base::Reference<ParameterGrp> QGIView::getParmGroupCol()
{
    return App::GetApplication().GetUserParameter()
           .GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("Mod/TechDraw/Colors");
}

//convert input font size in mm to scene units
//note that when used to set font size this will result in
//text that is smaller than sizeInMillimetres.  If exactly
//correct sized text is required, use exactFontSize.
int QGIView::calculateFontPixelSize(double sizeInMillimetres)
{
    // Calculate font size in pixels by using resolution conversion
    // and round to nearest integer
    return (int) (Rez::guiX(sizeInMillimetres) + 0.5);
}

int QGIView::calculateFontPixelWidth(const QFont &font)
{
    // Return the width of digit 0, most likely the most wide digit
    return Gui::QtTools::horizontalAdvance(QFontMetrics(font), QChar::fromLatin1('0'));
}

const double QGIView::DefaultFontSizeInMM = 2.5;

void QGIView::dumpRect(const char* text, QRectF rect) {
    Base::Console().Message("DUMP - %s - rect: (%.3f, %.3f) x (%.3f, %.3f)\n", text,
                            rect.left(), rect.top(), rect.right(), rect.bottom());
}

//determine the required font size to generate text with upper case
//letter height = nominalSize
int QGIView::exactFontSize(std::string fontFamily, double nominalSize)
{
    // Clamp minimum size to avoid Qt warning message in setPixelSize()
    double sceneSize = std::max(2., Rez::guiX(nominalSize));      //desired height in scene units
    QFont font;
    font.setFamily(QString::fromUtf8(fontFamily.c_str()));
    font.setPixelSize(sceneSize);

    QFontMetricsF fm(font);
    double capHeight = fm.capHeight();
    double ratio = sceneSize / capHeight;
    return (int) sceneSize * ratio;
}

void QGIView::makeMark(double xPos, double yPos, QColor color)
{
    QGIVertex* vItem = new QGIVertex(-1);
    vItem->setParentItem(this);
    vItem->setPos(xPos, yPos);
    vItem->setWidth(2.0);
    vItem->setRadius(20.0);
    vItem->setNormalColor(color);
    vItem->setFillColor(color);
    vItem->setPrettyNormal();
    vItem->setZValue(ZVALUE::VERTEX);
}

void QGIView::makeMark(Base::Vector3d pos, QColor color)
{
    makeMark(pos.x, pos.y, color);
}

void QGIView::makeMark(QPointF pos, QColor color)
{
    makeMark(pos.x(), pos.y(), color);
}

//! collect the child items of type T whose projection index appears in
//! indexes.  T is a pointer type; T::Type identifies the QGraphicsItem
//! subclass, so unrelated children are skipped without a dynamic_cast.
template <typename T>
std::vector<T> QGIView::getObjects(const std::vector<int>& indexes)
{
    std::vector<T> result;
    for (QGraphicsItem* child : childItems()) {
        if (child->type() != std::remove_pointer<T>::type::Type) {
            continue;
        }

        T object = static_cast<T>(child);
        if (std::find(indexes.begin(), indexes.end(), object->getProjIndex())
            != indexes.end()) {
            result.push_back(object);
        }
    }
    return result;
}

template std::vector<QGIEdge*> QGIView::getObjects<QGIEdge*>(const std::vector<int>&);

#include <Mod/TechDraw/Gui/moc_QGIView.cpp>
