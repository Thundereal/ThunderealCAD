/***************************************************************************
 *   Copyright (c) 2012-2014 Luke Parry <l.parry@warwick.ac.uk>            *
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

#ifndef DRAWINGGUI_QGRAPHICSITEMSVGTEMPLATE_H
#define DRAWINGGUI_QGRAPHICSITEMSVGTEMPLATE_H

#include <Mod/TechDraw/TechDrawGlobal.h>


class QGraphicsScene;
class QGraphicsSvgItem;
class QSvgRenderer;
class QFile;
class QString;

namespace TechDraw
{
class DrawSVGTemplate;
}

#include "QGITemplate.h"

namespace TechDrawGui
{
class QGSPage;

class TechDrawGuiExport QGISVGTemplate: public QGITemplate
{
    Q_OBJECT

public:
    explicit QGISVGTemplate(QGSPage* scene);
    ~QGISVGTemplate() override;

    enum
    {
        Type = QGraphicsItem::UserType + 153
    };
    int type() const override { return Type; }

    void draw() override;
    void updateView(bool update = false) override;

    TechDraw::DrawSVGTemplate* getSVGTemplate();

    /** \a svg with each text at ten times its size inside a one-tenth scale:
     * drawn the same, at the size it asks for. Qt's SVG text rounds a font
     * size down to whole units and draws the glyph through the rest of the
     * scale, so a template's 2.5 to 3.95 mm text was drawn at 76 to 80% of
     * its size, and from about 5x the fit zoom FreeType could not rasterize
     * such small glyphs at such a scale (register 578). For drawing only:
     * the template file and the document keep the text as written.
     */
    static QByteArray textAtItsSize(const QByteArray& svg);

protected:
    void openFile(const QFile& file);
    void load(const QByteArray& svgCode);

    void createClickHandles(void);

protected:
    bool firstTime;
    QGraphicsSvgItem* m_svgItem;
    QSvgRenderer* m_svgRender;
};// class QGISVGTemplate

}// namespace TechDrawGui

#endif// DRAWINGGUI_QGRAPHICSITEMSVGTEMPLATE_H
