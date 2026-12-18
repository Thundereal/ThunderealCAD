/***************************************************************************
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

#include "PreCompiled.h"
#ifndef _PreComp_
# include <cassert>

# include <QPainter>
# include <QStyleOptionGraphicsItem>
# include <QGraphicsScene>
# include <QGraphicsSceneMouseEvent>
# include <QGraphicsSceneHoverEvent>
#endif

#include <QGraphicsRectItem>
#include <Gui/DragAbort.h>

#include "QGIDecoration.h"
#include "QGICMark.h"
#include "QGIView.h"
#include "PreferencesGui.h"
#include "ZVALUE.h"


using namespace TechDrawGui;
using namespace TechDraw;

QGIDecoration::QGIDecoration() :
    m_colCurrent(Qt::black),
    m_styleCurrent(Qt::SolidLine),
    m_brushCurrent(Qt::SolidPattern),
    m_dragState(DECORNODRAG)
{
    setCacheMode(QGraphicsItem::NoCache);
    setAcceptHoverEvents(false);
    setFlag(QGraphicsItem::ItemIsSelectable, false);
    setFlag(QGraphicsItem::ItemIsMovable, false);
    setFlag(QGraphicsItem::ItemSendsGeometryChanges, true);

    setWidth(1.0);
}

void QGIDecoration::draw()
{
    if (!m_filterInstalled) {
        m_filterInstalled = true;
        setupEventFilter();
    }
    if (m_hasHover)
        setPrettyPre();
    else if (isSelected())
        setPrettySel();
    else
        setPrettyNormal();
    update();
}

void QGIDecoration::paint ( QPainter * painter, const QStyleOptionGraphicsItem * option, QWidget * widget) {
    QStyleOptionGraphicsItem myOption(*option);
    myOption.state &= ~QStyle::State_Selected;

    inherited::paint (painter, &myOption, widget);
}

void QGIDecoration::setWidth(double w)
{
    m_width = w;
    m_pen.setWidthF(m_width);
}

void QGIDecoration::setStyle(Qt::PenStyle s)
{
    m_styleCurrent = s;
    m_pen.setStyle(m_styleCurrent);
}

void QGIDecoration::setColor(QColor c)
{
    m_colNormal = c;
    m_colCurrent = c;
    m_pen.setColor(m_colCurrent);
    m_brush.setColor(m_colCurrent);
}

QColor QGIDecoration::prefNormalColor()
{
    return PreferencesGui::normalQColor();
}

QColor QGIDecoration::prefPreColor()
{
    return PreferencesGui::preselectQColor();
}

QColor QGIDecoration::prefSelectColor()
{
    return PreferencesGui::selectQColor();
}

QRectF QGIDecoration::boundingRect() const
{
    return childrenBoundingRect();
}


void QGIDecoration::makeMark(double x, double y)
{
    QGICMark* cmItem = new QGICMark(-1);
    cmItem->setParentItem(this);
    cmItem->setPos(x, y);
    cmItem->setThick(2.0);
    cmItem->setSize(40.0);
    cmItem->setZValue(ZVALUE::VERTEX);
}

void QGIDecoration::makeMark(Base::Vector3d v)
{
    makeMark(v.x, v.y);
}

QGIDecoration::~QGIDecoration()
{
    // a drag still registered calls back into this item no more
    Gui::DragAbort::end(m_dragToken);
    releaseAncestors();
}

void QGIDecoration::mousePressEvent(QGraphicsSceneMouseEvent * event)
{
//    Base::Console().Message("QGID::mousePressEvent() - %s\n", getViewName());
    m_dragState = DECORDRAGSTARTED;

    QGraphicsItem::mousePressEvent(event);
}

void QGIDecoration::mouseMoveEvent(QGraphicsSceneMouseEvent * event)
{
    if (m_dragState == DECORDRAGSTARTED) {
        m_dragState = DECORDRAGGING;
    }
    QGraphicsItem::mouseMoveEvent(event);
}

void QGIDecoration::mouseReleaseEvent(QGraphicsSceneMouseEvent * event)
{
//    Base::Console().Message("QGID::mouseReleaseEvent() - %s\n", getViewName());
    if (m_dragState == DECORDRAGGING) {
        onDragFinished();
    }
    m_dragState = DECORNODRAG;

    QGraphicsItem::mouseReleaseEvent(event);
}

void QGIDecoration::onDragFinished()
{
    //override this
}

void QGIDecoration::setFeature(App::DocumentObject *obj)
{
    m_feature = App::DocumentObjectT(obj);
}

App::DocumentObject *QGIDecoration::getFeature() const
{
    return m_feature.getObject();
}

void QGIDecoration::setupEventFilter()
{
    if (m_moveProxy)
        m_moveProxy->installSceneEventFilter(this);
}

bool QGIDecoration::sceneEventFilter(QGraphicsItem *watched, QEvent *event)
{
    if (watched == m_moveProxy) {
        switch(event->type()) {
        case QEvent::GraphicsSceneMousePress:
            m_oldPos = this->pos();
            dragPressed(watched);
            mousePressEvent(static_cast<QGraphicsSceneMouseEvent*>(event));
            return true;
        case QEvent::GraphicsSceneMouseMove:
            dragMoved(watched);
            mouseMoveEvent(static_cast<QGraphicsSceneMouseEvent*>(event));
            onItemMoved(watched, m_oldPos, static_cast<QGraphicsSceneMouseEvent*>(event));
            return true;
        case QEvent::GraphicsSceneMouseRelease:
            mouseReleaseEvent(static_cast<QGraphicsSceneMouseEvent*>(event));
            onItemMoved(watched, m_oldPos, static_cast<QGraphicsSceneMouseEvent*>(event));
            dragEnded();
            return true;
        case QEvent::GraphicsSceneHoverEnter:
            hoverEnterEvent(static_cast<QGraphicsSceneHoverEvent*>(event));
            return true;
        case QEvent::GraphicsSceneHoverLeave:
            hoverLeaveEvent(static_cast<QGraphicsSceneHoverEvent*>(event));
            return true;
        default:
            return false;
        }
    }
    else {
        // a part's hover is the whole decoration's (register 608): every
        // part lit, what it makes named; the part lights itself too
        if (event->type() == QEvent::GraphicsSceneHoverEnter
            || event->type() == QEvent::GraphicsSceneHoverLeave) {
            if (m_hoverParts.count(watched) || m_moveableItems.count(watched)) {
                auto hover = static_cast<QGraphicsSceneHoverEvent*>(event);
                if (event->type() == QEvent::GraphicsSceneHoverEnter) {
                    QGIView::preselectItem(this, hover->scenePos());
                    setPreselect(true);
                }
                else {
                    QGIView::unpreselectItem(this);
                    setPreselect(false);
                }
            }
            return false;
        }
        auto it = m_moveableItems.find(watched);
        if (it == m_moveableItems.end())
            return false;

        switch(event->type()) {
        case QEvent::GraphicsSceneMousePress:
            if (!m_busy) {
                dragPressed(watched);
            }
            break;
        case QEvent::GraphicsSceneMouseMove:
        case QEvent::GraphicsSceneMouseRelease:
            if (!m_busy) {
                Base::StateLocker guard(m_busy);
                if (event->type() == QEvent::GraphicsSceneMouseMove) {
                    dragMoved(watched);
                }
                it->second = watched->pos();
                scene()->sendEvent(watched, event);
                onItemMoved(watched, it->second, static_cast<QGraphicsSceneMouseEvent*>(event));
                if (event->type() == QEvent::GraphicsSceneMouseRelease) {
                    dragEnded();
                }
                return true;
            }
            break;
        default:
            break;
        }
    }
    return false;
}

void QGIDecoration::setPreselect(bool enable)
{
    if (m_hasHover != enable) {
        m_hasHover = enable;
        if (m_hasHover)
            setPrettyPre();
        else if (isSelected())
            setPrettySel();
        else
            setPrettyNormal();
        update();
    }
}

QVariant QGIDecoration::itemChange(GraphicsItemChange change, const QVariant &value)
{
    if (change == ItemSelectedHasChanged && scene()) {
        if(isSelected())
            setPrettySel();
        else if (m_hasHover)
            setPrettyPre();
        else
            setPrettyNormal();
    }
    return inherited::itemChange(change, value);
}

void QGIDecoration::addMovableItem(QGraphicsItem *item)
{
    if (m_moveableItems.emplace(item, QPointF()).second) {
        item->setFlag(QGraphicsItem::ItemIsMovable, true);
        item->installSceneEventFilter(this);
    }
}

void QGIDecoration::addHoverPart(QGraphicsItem *item)
{
    if (item && m_hoverParts.insert(item).second) {
        item->installSceneEventFilter(this);
    }
}

void QGIDecoration::removeHoverPart(QGraphicsItem *item)
{
    if (m_hoverParts.erase(item)) {
        item->removeSceneEventFilter(this);
    }
}

void QGIDecoration::removeMovableItem(QGraphicsItem *item)
{
    if (m_moveableItems.erase(item)) {
        item->setFlag(QGraphicsItem::ItemIsMovable, false);
        item->removeSceneEventFilter(this);
    }
}

void QGIDecoration::clearMovableItems()
{
    for (auto &v : m_moveableItems) {
        v.first->setFlag(QGraphicsItem::ItemIsMovable, false);
        v.first->removeSceneEventFilter(this);
    }
    m_moveableItems.clear();
}

void QGIDecoration::onItemMoved(QGraphicsItem *, QPointF &, QGraphicsSceneMouseEvent *)
{
}

bool QGIDecoration::canAbortDrag(QGraphicsItem *) const
{
    return false;
}

void QGIDecoration::onDragAborted(QGraphicsItem *)
{
}

//! a press on the move proxy or a movable item: a click until it moves
void QGIDecoration::dragPressed(QGraphicsItem *item)
{
    Gui::DragAbort::end(m_dragToken);
    m_dragToken = 0;
    holdAncestors(item);
    m_dragItem = item;
    m_dragStart = item == m_moveProxy ? pos() : item->pos();
    m_dragHasMoved = false;
}

//! the first move of the item pressed: a drag, registered so that Esc or
//! another mouse button aborts it (docs/DragAbort.md)
void QGIDecoration::dragMoved(QGraphicsItem *item)
{
    if (item == m_dragItem) {
        m_dragHasMoved = true;
    }
    if (m_dragToken || item != m_dragItem || !canAbortDrag(item)) {
        return;
    }
    Gui::DragAbort::Drag drag;
    drag.button = Qt::LeftButton;
    drag.abort = [this] { abortDrag(); };
    drag.name = "TechDraw decoration";
    m_dragToken = Gui::DragAbort::begin(std::move(drag));
}

//! released: what the release did (onItemMoved) is the drag's end
void QGIDecoration::dragEnded()
{
    Gui::DragAbort::end(m_dragToken);
    m_dragToken = 0;
    releaseAncestors();
    m_dragItem = nullptr;
    m_dragHasMoved = false;
}

//! Esc or another mouse button during the drag: the item back where it was
//! at the press and let go of. The release that would have committed it is
//! taken by Gui::DragAbort, so nothing is written, no transaction opened,
//! and no deferred commit armed.
void QGIDecoration::abortDrag()
{
    QGraphicsItem *item = m_dragItem;
    m_dragToken = 0;
    m_dragItem = nullptr;
    releaseAncestors();
    if (!item) {
        return;
    }
    if (item == m_moveProxy) {
        setPos(m_dragStart);
    }
    else {
        item->setPos(m_dragStart);
    }
    m_dragState = DECORNODRAG;
    if (scene()) {
        if (QGraphicsItem *grabber = scene()->mouseGrabberItem()) {
            grabber->ungrabMouse();
        }
        forgetQtMove(scene());
    }
    onDragAborted(item);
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

void QGIDecoration::forgetQtMove(QGraphicsScene *scene)
{
    // Qt keeps where each item it moves stood when its move began, from the
    // first move to the release, which is where it forgets them. An aborted
    // drag's release is taken by Gui::DragAbort, so Qt went on keeping the
    // line's, and the next drag -- an end mark's -- was not added: Qt moved
    // the mark from (0, 0), and the turn worked out from it came out a quarter
    // turn (register 669). A release of Qt's own, on an item that is nothing
    // here, makes it forget.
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

void QGIDecoration::holdAncestors(QGraphicsItem *item)
{
    releaseAncestors();
    // the move proxy's drag moves this whole item, as it is meant to
    if (!item || item == m_moveProxy) {
        return;
    }
    for (QGraphicsItem *p = item->parentItem(); p; p = p->parentItem()) {
        if ((p->flags() & QGraphicsItem::ItemIsMovable) && p->isSelected()) {
            p->setFlag(QGraphicsItem::ItemIsMovable, false);
            m_heldMovable.push_back(p);
        }
    }
}

void QGIDecoration::releaseAncestors()
{
    for (QGraphicsItem *p : m_heldMovable) {
        p->setFlag(QGraphicsItem::ItemIsMovable, true);
    }
    m_heldMovable.clear();
}

void QGIDecoration::hoverEnterEvent(QGraphicsSceneHoverEvent *event)
{
    // named in the status bar as what it makes (register 608): a detail
    // highlight's shape is its move proxy, whose hover comes here
    QGIView::preselectItem(this, event->scenePos());
    setPreselect(true);
    inherited::hoverEnterEvent(event);
}

void QGIDecoration::hoverLeaveEvent(QGraphicsSceneHoverEvent *event)
{
    QGIView::unpreselectItem(this);
    setPreselect(false);
    inherited::hoverLeaveEvent(event);
}

QPainterPath QGIDecoration::shape() const
{
    QPainterPath path;
    for (auto child : childItems()) {
        if (child->isVisible())
            path.addPath(child->shape());
    }
    return path;
}
