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
# include <algorithm>
# include <cassert>

# include <QGraphicsScene>
# include <QGraphicsSceneHoverEvent>
# include <QPainter>
# include <QPainterPath>
# include <QPolygonF>
# include <QStyleOptionGraphicsItem>
#endif

#include <App/Application.h>

#include <Gui/Selection.h>

#include <Mod/TechDraw/App/DrawView.h>

#include "QGIPrimPath.h"
#include "PreferencesGui.h"
#include "QGSPage.h"
#include "QGIView.h"


using namespace TechDrawGui;
using namespace TechDraw;

QGIPrimPath::QGIPrimPath():
    m_width(0),
    m_capStyle(Qt::RoundCap),
    m_fillStyleCurrent (Qt::NoBrush),
//    m_fillStyleCurrent (Qt::SolidPattern),
    m_fillOverride(false)
{
    setCacheMode(QGraphicsItem::NoCache);
    setFlag(QGraphicsItem::ItemIsSelectable, true);
    setFlag(QGraphicsItem::ItemIsMovable, false);
    setFlag(QGraphicsItem::ItemSendsScenePositionChanges, true);
    setFlag(QGraphicsItem::ItemSendsGeometryChanges, true);
    setAcceptHoverEvents(true);

    multiselectActivated = false;

    m_colOverride = false;
    m_colNormal = getNormalColor();
    m_colCurrent = m_colNormal;
    m_styleCurrent = Qt::SolidLine;

    multiselectActivated = false;

    m_capStyle = prefCapStyle();

    m_fillDef = Qt::NoBrush;
    m_fillSelect = Qt::SolidPattern;
    m_fillNormal = m_fillDef;
    m_fillStyleCurrent = m_fillNormal;

    m_colDefFill = Qt::white;
//    m_colDefFill = Qt::transparent;
    setFillColor(m_colDefFill);

    setPrettyNormal();
}

QVariant QGIPrimPath::itemChange(GraphicsItemChange change, const QVariant &value)
{
    if (change == ItemSceneHasChanged) {
        updatePickBand();
    }
    if (change == ItemSelectedHasChanged && scene()) {
        if(isSelected()) {
            setPrettySel();
        } else if (m_marked) {
            setPrettyPre();
        } else {
            setPrettyNormal();
        }
    }
    return inherited::itemChange(change, value);
}

void QGIPrimPath::hoverEnterEvent(QGraphicsSceneHoverEvent *event)
{
    // named in the status bar, as the 3D view's hover names what it is over;
    // before the light, which the page would otherwise put out with the last
    QGIView::preselectItem(this, event->scenePos());
    setPreselect(true);
    inherited::hoverEnterEvent(event);
}

void QGIPrimPath::hoverLeaveEvent(QGraphicsSceneHoverEvent *event)
{
    QGIView::unpreselectItem(this);
    setPreselect(false);
    inherited::hoverLeaveEvent(event);
}

void QGIPrimPath::setPreselect(bool enable)
{
    if (m_hasHover != enable) {
        m_hasHover = enable;
        if (enable || m_marked)
            setPrettyPre();
        else if (isSelected())
            setPrettySel();
        else
            setPrettyNormal();
        update();
    }
}

void QGIPrimPath::setMarked(bool on)
{
    if (m_marked == on)
        return;
    m_marked = on;
    if (on || m_hasHover)
        setPrettyPre();
    else if (isSelected())
        setPrettySel();
    else
        setPrettyNormal();
    update();
}

void QGIPrimPath::setPrettyNormal() {
    m_pretty = false;
    m_colCurrent = m_colNormal;
    m_fillColorCurrent = m_colNormalFill;
}

void QGIPrimPath::setPrettyPre() {
//    Base::Console().Message("QGIPP::setPrettyPre()\n");
    m_pretty = true;
    m_colCurrent = getPreColor();
    if (!m_fillOverride) {
        m_fillColorCurrent = getPreColor();
    }
}

void QGIPrimPath::setPrettySel() {
//    Base::Console().Message("QGIPP::setPrettySel()\n");
    m_pretty = true;
    m_colCurrent = getSelectColor();
    if (!m_fillOverride) {
        m_fillColorCurrent = getSelectColor();
    }
}

//wf: why would a face use its parent's normal colour?
//this always goes to parameter
QColor QGIPrimPath::getNormalColor()
{
    QGIView *parent;

    if (m_colOverride) {
        return m_colNormal;
    }

    QGraphicsItem* qparent = parentItem();
    if (!qparent) {
        parent = nullptr;
    } else {
        parent = dynamic_cast<QGIView *> (qparent);
    }

    if (parent) {
        return parent->getNormalColor();
    }
    return PreferencesGui::normalQColor();
}

QColor QGIPrimPath::getPreColor()
{
    QGIView *parent;
    QGraphicsItem* qparent = parentItem();
    if (!qparent) {
        parent = nullptr;
    } else {
        parent = dynamic_cast<QGIView *> (qparent);
    }

    if (parent) {
        return parent->getPreColor();
    }
    return PreferencesGui::preselectQColor();
}

QColor QGIPrimPath::getSelectColor()
{
    QGIView *parent;
    QGraphicsItem* qparent = parentItem();
    if (!qparent) {
        parent = nullptr;
    } else {
        parent = dynamic_cast<QGIView *> (qparent);
    }

    if (parent) {
        return parent->getSelectColor();
    }
    return PreferencesGui::selectQColor();
}

void QGIPrimPath::setStrokeWidth(double w)
{
    if (w != m_strokeWidth) {
        prepareGeometryChange();
        m_strokeWidth = w;
        m_boundingRect = QRectF();
        m_shapePath = QPainterPath();
        update();
    }
}

void QGIPrimPath::setWidth(double w)
{
    m_width = w;
    updatePickBand();
}

void QGIPrimPath::setPickRadius(double px)
{
    m_pickRadius = px;
    updatePickBand();
}

void QGIPrimPath::usePickBand()
{
    setPickRadius(PreferencesGui::edgePickRadius());
}

bool QGIPrimPath::onInk(const QPointF& local) const
{
    if (m_fillSelect != Qt::NoBrush && m_path.contains(local)) {
        return true;
    }
    const double reach = std::max(m_width / 2.0, pickScale() / 2.0);
    const double reach2 = reach * reach;
    for (const QPolygonF& poly : m_path.toSubpathPolygons()) {
        if (poly.size() == 1) {
            const QPointF d = local - poly.front();
            if (d.x() * d.x() + d.y() * d.y() <= reach2) {
                return true;
            }
        }
        for (int i = 1; i < poly.size(); ++i) {
            const QPointF a = poly[i - 1];
            const QPointF ab = poly[i] - a;
            const double len2 = ab.x() * ab.x() + ab.y() * ab.y();
            double t = 0.0;
            if (len2 > 0.0) {
                t = ((local.x() - a.x()) * ab.x() + (local.y() - a.y()) * ab.y()) / len2;
                t = std::max(0.0, std::min(1.0, t));
            }
            const QPointF d = local - (a + ab * t);
            if (d.x() * d.x() + d.y() * d.y() <= reach2) {
                return true;
            }
        }
    }
    return false;
}

double QGIPrimPath::pickScale() const
{
    auto page = dynamic_cast<QGSPage*>(scene());
    return page ? page->pickScale() : 1.0;
}

void QGIPrimPath::updatePickBand()
{
    if (m_pickRadius <= 0.0) {
        return;
    }
    setStrokeWidth(std::max(2.0 * m_pickRadius * pickScale(), m_width));
}

QRectF QGIPrimPath::frameRect() const
{
    if (m_frameRect.isNull()) {
        if (m_frameBand <= 0.0) {
            m_frameRect = m_path.controlPointRect();
        }
        else {
            QPen pen;
            pen.setWidthF(m_frameBand);
            m_frameRect = shapeFromPath(m_path, pen, m_fillSelect != Qt::NoBrush).controlPointRect();
        }
    }
    return m_frameRect;
}

void QGIPrimPath::setStyle(Qt::PenStyle s)
{
// TODO: edge lines for faces are drawn with setStyle(Qt::NoPen) and trigger this message.
//    Base::Console().Warning("QGIPP::setStyle(Qt: %d) is deprecated. Use setLinePen instead\n", s);
    m_styleNormal = s;
    m_styleCurrent = s;
}

void QGIPrimPath::setStyle(int s)
{
// TODO: edge lines for faces are drawn with setStyle(Qt::NoPen) and trigger this message.
//    Base::Console().Warning("QGIPP::setStyle(int: %d) is deprecated. Use setLinePen instead\n", s);
    m_styleCurrent = static_cast<Qt::PenStyle>(s);
    m_styleNormal = static_cast<Qt::PenStyle>(s);
}

void QGIPrimPath::setNormalColor(QColor c)
{
    m_colNormal = c;
    m_colOverride = true;
    m_colCurrent = m_colNormal;
}

void QGIPrimPath::setCapStyle(Qt::PenCapStyle c)
{
    m_capStyle = c;
}

Base::Reference<ParameterGrp> QGIPrimPath::getParmGroup()
{
    return Preferences::getPreferenceGroup("Colors");
}

void QGIPrimPath::setTools() const
{
    // The width as asked, fractions and all: QPen::setWidth(int) cut it to
    // whole scene units, so a 0.35 mm line drew and printed at 0.3 mm and
    // one under 0.1 mm turned into a hairline (register 701). A width of 0
    // is still Qt's cosmetic pen, one device pixel at any zoom.
    m_pen.setWidthF(m_width);
    m_pen.setColor(m_colCurrent);
    m_pen.setStyle(m_styleCurrent);
    m_pen.setCapStyle(m_capStyle);
    m_brush.setStyle(m_fillStyleCurrent);
    m_brush.setColor(m_fillColorCurrent);
}

QPainterPath QGIPrimPath::opaqueArea() const
{
    if (m_brush.isOpaque())
        return isClipped() ? clipPath() : shape();
    return QGraphicsItem::opaqueArea();
}

//EdgeCapStyle param changed from UInt (Qt::PenCapStyle) to Int (QComboBox index)
Qt::PenCapStyle QGIPrimPath::prefCapStyle()
{
    return (Qt::PenCapStyle)Preferences::LineCapStyle();
}

void QGIPrimPath::mousePressEvent(QGraphicsSceneMouseEvent *event)
{
    Qt::KeyboardModifiers originalModifiers = event->modifiers();
    if (event->button()&Qt::LeftButton) {
        multiselectActivated = false;
    }

    if (event->button() == Qt::LeftButton
        && multiselectEligible()
        && PreferencesGui::multiSelection()) {

        auto parent = dynamic_cast<QGIView *>(parentItem());
        if (parent) {
            std::vector<Gui::SelectionObject> selection = Gui::Selection().getSelectionEx();
            if (selection.size() == 1
                && selection.front().getObject() == parent->getViewObject()) {

                multiselectActivated = true;
                event->setModifiers(originalModifiers | Qt::ControlModifier);
            }
        }
    }

    inherited::mousePressEvent(event);

    event->setModifiers(originalModifiers);
}

void QGIPrimPath::mouseReleaseEvent(QGraphicsSceneMouseEvent *event)
{
    Qt::KeyboardModifiers originalModifiers = event->modifiers();
    if ((event->button()&Qt::LeftButton) && multiselectActivated) {
        if (PreferencesGui::multiSelection()) {
            event->setModifiers(originalModifiers | Qt::ControlModifier);
        }

        multiselectActivated = false;
    }

    inherited::mouseReleaseEvent(event);

    event->setModifiers(originalModifiers);
}

void QGIPrimPath::setFill(QColor c, Qt::BrushStyle s) {
    setFillColor(c);
    m_fillNormal = s;
    m_fillStyleCurrent = s;
}

void QGIPrimPath::setFill(QBrush b) {
    setFillColor(b.color());
    m_fillNormal = b.style();
    m_fillStyleCurrent = b.style();
}

void QGIPrimPath::resetFill() {
    m_colNormalFill = m_colDefFill;
    m_fillNormal = m_fillDef;
    m_fillStyleCurrent = m_fillDef;
}

//set PlainFill
void QGIPrimPath::setFillColor(QColor c)
{
    m_colNormalFill = c;
    m_fillColorCurrent = m_colNormalFill;
}

void QGIPrimPath::paint(QPainter * painter, const QStyleOptionGraphicsItem * option, QWidget * widget)
{
    (void)option;
    (void)widget;
    setTools();
    painter->setPen(m_pen);
    painter->setBrush(m_brush);
    painter->drawPath(path());
}

QPainterPath QGIPrimPath::path() const
{
    return m_path;
}

void QGIPrimPath::setPath(const QPainterPath &path)
{
    if (m_path == path)
        return;
    prepareGeometryChange();
    m_path = path;
    m_shapePath = QPainterPath();
    m_boundingRect = QRectF();
    m_frameRect = QRectF();
    update();
}

// Copied from Qt's qgraphicsitem.cpp
QPainterPath QGIPrimPath::shapeFromPath(const QPainterPath &path, const QPen &pen, bool filled)
{
    // We unfortunately need this hack as QPainterPathStroker will set a width of 1.0
    // if we pass a value of 0.0 to QPainterPathStroker::setWidth()
    const qreal penWidthZero = qreal(0.00000001);

    if (path == QPainterPath() || pen == Qt::NoPen)
        return path;
    QPainterPathStroker ps;
    ps.setCapStyle(pen.capStyle());
    if (pen.widthF() <= 0.0)
        ps.setWidth(penWidthZero);
    else
        ps.setWidth(pen.widthF());
    ps.setJoinStyle(pen.joinStyle());
    ps.setMiterLimit(pen.miterLimit());
    QPainterPath p = ps.createStroke(path);
    if (filled)
        p.addPath(path);
    return p;
}

QPainterPath QGIPrimPath::shape() const
{
    if (m_shapePath.isEmpty()) {
        if (m_pickRadius > 0.0 && m_strokeWidth > 0.0) {
            m_shapePath = pickShape();
        }
        else {
            QPen pen;
            pen.setWidthF(m_strokeWidth);
            m_shapePath = shapeFromPath(m_path, pen, m_fillSelect != Qt::NoBrush);
        }
    }
    return m_shapePath;
}

// Everything within half the band of the path. Not the path stroked whole:
// where the band is wider than a curve's radius -- a small circle or a dot
// zoomed out -- the stroke's inner side folds over the centre and cancels the
// outer one, and a hole opens there that can swallow the line itself (a
// vertex zoomed out was picked on a ring round it, never near it). Each
// straight piece of the flattened path stroked on its own is a capsule, and
// capsules only add up.
QPainterPath QGIPrimPath::pickShape() const
{
    QPainterPath pieces;
    for (const QPolygonF& poly : m_path.toSubpathPolygons()) {
        if (poly.size() == 1) {
            pieces.moveTo(poly.front());
            pieces.lineTo(poly.front());
        }
        for (int i = 1; i < poly.size(); ++i) {
            pieces.moveTo(poly[i - 1]);
            pieces.lineTo(poly[i]);
        }
    }
    QPainterPathStroker stroker;
    stroker.setWidth(m_strokeWidth);
    stroker.setCapStyle(Qt::RoundCap);
    stroker.setJoinStyle(Qt::RoundJoin);
    QPainterPath band = stroker.createStroke(pieces);
    // a filled item (a vertex's dot) is picked all over it; united, as the
    // dot's own winding could cancel the band's where they overlap
    return m_fillSelect != Qt::NoBrush ? band.united(m_path) : band;
}

QRectF QGIPrimPath::boundingRect() const
{
    if (m_boundingRect.isNull()) {
        if (m_strokeWidth == 0.0)
            m_boundingRect = m_path.controlPointRect();
        else if (m_path.isEmpty()) {
            // nothing drawn, nothing to pick: no band round a point at the
            // item's origin (a dimension in error with nothing to draw)
            m_boundingRect = QRectF();
        }
        else if (m_pickRadius > 0.0) {
            // the pick band reaches half its width past the path: no need to
            // make the shape, which is left until something is looked for
            // under the pointer here
            const double half = m_strokeWidth / 2.0;
            m_boundingRect = m_path.controlPointRect().adjusted(-half, -half, half, half);
        }
        else {
            m_boundingRect = shape().controlPointRect();
        }
    }
    return m_boundingRect;
}
