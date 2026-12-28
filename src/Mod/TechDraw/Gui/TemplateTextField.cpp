/***************************************************************************
 *   Copyright (c) 2015 Ian Rees <ian.rees@gmail.com>                      *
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
  #include <QApplication>
  #include <QGraphicsSceneMouseEvent>
  #include <QInputDialog>
  #include <QLineEdit>
  #include <QTextDocument>
#endif // #ifndef _PreCmp_

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Console.h>
#include <Mod/TechDraw/App/DrawTemplate.h>

#include "DlgTemplateField.h"
#include "PreferencesGui.h"
#include "TemplateTextField.h"

using namespace TechDrawGui;

TemplateTextField::TemplateTextField(QGraphicsItem *parent,
                                     TechDraw::DrawTemplate *myTmplte,
                                     const std::string &myFieldName)
    : QGraphicsItemGroup(parent),
      tmplte(myTmplte),
      fieldNameStr(myFieldName)
{
    setToolTip(QObject::tr("Click to update text"));
    m_rect = new QGraphicsRectItem();
    addToGroup(m_rect);
    QPen rectPen(Qt::transparent);
    QBrush rectBrush(Qt::NoBrush);
    m_rect->setPen(rectPen);
    m_rect->setBrush(rectBrush);

    m_line = new QGraphicsPathItem();
    addToGroup(m_line);

    setAcceptHoverEvents(true);
 }

void TemplateTextField::setLit(bool lit)
{
    if (!lit) {
        m_rect->setPen(QPen(Qt::transparent));
        m_rect->setBrush(QBrush(Qt::NoBrush));
        return;
    }
    QColor pre = PreferencesGui::preselectQColor();
    QPen pen(pre);
    pen.setCosmetic(true);
    m_rect->setPen(pen);
    pre.setAlpha(48);
    m_rect->setBrush(QBrush(pre));
}

void TemplateTextField::hoverEnterEvent(QGraphicsSceneHoverEvent *event)
{
    setLit(true);
    QGraphicsItemGroup::hoverEnterEvent(event);
}

void TemplateTextField::hoverLeaveEvent(QGraphicsSceneHoverEvent *event)
{
    setLit(false);
    QGraphicsItemGroup::hoverLeaveEvent(event);
}

void TemplateTextField::mousePressEvent(QGraphicsSceneMouseEvent *event)
{
    // the left button alone: the others are the page's, its menu and its
    // navigation, and the field is there at all times (register 1303)
    if (event->button() != Qt::LeftButton) {
        event->ignore();
        return;
    }
    if ( tmplte && m_rect->rect().contains(event->pos()) ) {
        event->accept();
    } else {
        QGraphicsItemGroup::mousePressEvent(event);
    }
}

void TemplateTextField::mouseReleaseEvent(QGraphicsSceneMouseEvent *event)
{
    // a click, not the end of a drag that happens to end in the field
    if (event->button() != Qt::LeftButton
        || (event->screenPos() - event->buttonDownScreenPos(Qt::LeftButton)).manhattanLength()
            >= QApplication::startDragDistance()) {
        event->accept();
        return;
    }
    if ( tmplte && m_rect->rect().contains(event->pos()) ) {
        event->accept();

        DlgTemplateField ui;

        ui.setFieldName(fieldNameStr);
        ui.setFieldContent(tmplte->EditableTexts[fieldNameStr]);

        if (ui.exec() == QDialog::Accepted) {
        //WF: why is this escaped?
        //    "<" is converted elsewhere and no other characters cause problems.
        //    escaping causes "&" to appear as "&amp;" etc
//            QString qsClean = ui.getFieldContent().toHtmlEscaped();
            QString qsClean = ui.getFieldContent();
            std::string utf8Content = qsClean.toUtf8().constData();
            // An undo step of its own, as the annotation editors make
            // theirs; none for a text left as it was. A step already open
            // -- a task panel's -- takes the write and stays open (331)
            if (utf8Content != tmplte->EditableTexts[fieldNameStr]) {
                App::Document* doc = tmplte->getDocument();
                const bool open = App::GetApplication().getActiveTransaction()
                    || (doc && doc->hasPendingTransaction());
                if (!open) {
                    App::GetApplication().setActiveTransaction("Edit template text");
                }
                tmplte->EditableTexts.setValue(fieldNameStr, utf8Content);
                if (!open) {
                    App::GetApplication().closeActiveTransaction();
                }
            }
        }

    } else {
        QGraphicsItemGroup::mouseReleaseEvent(event);
    }
}

void TemplateTextField::setRectangle(QRectF rect)
{
    prepareGeometryChange();
    m_rect->setRect(rect);
}

QRectF TemplateTextField::boundingRect() const
{
    return childrenBoundingRect();
}

QPainterPath TemplateTextField::shape() const
{
    QPainterPath path;
    path.addRect(m_rect->rect());
    return path;
}

void TemplateTextField::setLine(QPointF from, QPointF to)
{
    prepareGeometryChange();
    QPainterPath path(from);
    path.lineTo(to);
    m_line->setPath(path);
}

void TemplateTextField::setMarked(bool marked)
{
    m_line->setVisible(marked);
}

bool TemplateTextField::isMarked() const
{
    // its own state, not that of what it is in: a hidden page has none shown
    return m_line->isVisibleTo(this);
}

void TemplateTextField::setLineColor(QColor color)
{
    QPen pen(color);
    pen.setWidth(5);
    m_line->setPen(pen);
}
