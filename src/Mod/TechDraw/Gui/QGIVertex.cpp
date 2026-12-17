/***************************************************************************
 *   Copyright (c) 2013 Luke Parry <l.parry@warwick.ac.uk>                 *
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

# include <QPainter>
# include <QPainterPath>
# include <QStyleOptionGraphicsItem>
#endif

#include "QGIVertex.h"
#include "PreferencesGui.h"
#include "QGIPrimPath.h"


using namespace TechDrawGui;

QGIVertex::QGIVertex(int index) :
    projIndex(index),
    m_radius(2)
{
    QColor vertexColor = PreferencesGui::vertexQColor();
    setFill(vertexColor, Qt::SolidPattern);

    setRadius(m_radius);
    setPickRadius(PreferencesGui::edgePickRadius());
}

void QGIVertex::setRadius(float r)
{
    m_radius = r;
    QPainterPath p;
    p.addEllipse(-r/2.0, -r/2.0, r, r);
    setPath(p);
    updatePickBand();
}

QPainterPath QGIVertex::shape() const
{
    if (m_pickRadius <= 0.0) {
        return QGIPrimPath::shape();
    }
    if (m_shapePath.isEmpty()) {
        const double r = m_radius / 2.0 + m_strokeWidth / 2.0;
        m_shapePath.addEllipse(QPointF(0.0, 0.0), r, r);
    }
    return m_shapePath;
}

void QGIVertex::updatePickBand()
{
    if (m_pickRadius <= 0.0) {
        return;
    }
    // the band is what the pick disc (shape()) reaches past the dot, whose
    // diameter m_radius is
    const double reach = m_pickRadius * pickScale() - m_radius / 2.0;
    setStrokeWidth(std::max(0.0, 2.0 * reach));
}

Base::Vector2d QGIVertex::toVector2d() const
{
    QPointF center = boundingRect().center();
    center = mapToScene(center);
    return Base::Vector2d(center.x(), center.y());
}

Base::Vector2d QGIVertex::vector2dBetweenPoints(const QGIVertex* p2) const
{
    return p2->toVector2d() - toVector2d();
}
