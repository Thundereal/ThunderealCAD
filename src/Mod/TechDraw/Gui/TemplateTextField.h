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

#ifndef DRAWINGGUI_TEMPLATETEXTFIELD_H
#define DRAWINGGUI_TEMPLATETEXTFIELD_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QGraphicsItemGroup>
#include <QGraphicsRectItem>
#include <QGraphicsPathItem>

namespace TechDraw {
class DrawTemplate;
}

namespace TechDrawGui
{
    /// QGraphicsItemGroupm-derived class for the text fields in title blocks
    /*!
     * Makes an area on the drawing that's clickable, so appropriate
     * Properties of the template can be modified.
     */
class TechDrawGuiExport TemplateTextField : public QGraphicsItemGroup
{
    public:
        TemplateTextField(QGraphicsItem *parent,
                          TechDraw::DrawTemplate *myTmplte,
                          const std::string &myFieldName);

        ~TemplateTextField() override = default;

        enum {Type = QGraphicsItem::UserType + 160};
        int type() const override { return Type;}

        /// Returns the field name that this TemplateTextField represents
        std::string fieldName() const { return fieldNameStr; }

        /// Whether it is \a templ's text \a name: a page given another
        /// template keeps its items, and the names may be the same
        bool isOf(const TechDraw::DrawTemplate* templ, const std::string& name) const
        {
            return tmplte == templ && fieldNameStr == name;
        }

        void setRectangle(QRectF rect);
        void setLine(QPointF from, QPointF to);
        void setLineColor(QColor color);

        /// The coloured line under the text, which goes with the page's
        /// frames. The field takes the pointer and the click with it or
        /// without it (register 1303)
        void setMarked(bool marked);
        bool isMarked() const;

        /// Lit no more: before a print or an export draws the page
        void unlight() { setLit(false); }

    protected:
        TechDraw::DrawTemplate *tmplte;
        std::string fieldNameStr;

        /// Need this to properly handle mouse release
        void mousePressEvent(QGraphicsSceneMouseEvent *event) override;

        /// Trigger the dialog for editing template text
        void mouseReleaseEvent(QGraphicsSceneMouseEvent *event) override;

        /// The mouse over the field: the area a click edits lit in the
        /// preselection colour, as page items light (register 608)
        void hoverEnterEvent(QGraphicsSceneHoverEvent *event) override;
        void hoverLeaveEvent(QGraphicsSceneHoverEvent *event) override;
        void setLit(bool lit);

        /// Where the field is: its rectangle and underline, as they are set
        /// now -- a group's own rectangle is kept from when its children
        /// were added, which here is before they were placed, so the mouse
        /// over the field did not reach it (register 608)
        QRectF boundingRect() const override;
        /// the area a click edits
        QPainterPath shape() const override;

        QGraphicsRectItem* m_rect;
        QGraphicsPathItem* m_line;
};
}   // namespace TechDrawGui

#endif // #ifndef DRAWINGGUI_TEMPLATETEXTFIELD_H
