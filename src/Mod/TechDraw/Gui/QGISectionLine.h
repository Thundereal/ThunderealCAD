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

#ifndef TECHDRAWGUI_QGISECTIONLINE_H
#define TECHDRAWGUI_QGISECTIONLINE_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QColor>
#include <QElapsedTimer>
#include <QFont>
#include <QPainterPath>
#include <QPointF>

#include <Base/Vector3D.h>
#include <Mod/TechDraw/App/DrawViewSection.h>

#include "QGIDecoration.h"
#include "QGCustomText.h"


class QGraphicsSceneContextMenuEvent;

namespace TechDrawGui
{

class QGIArrow;
class QGCustomText;
class QGIEdge;

class TechDrawGuiExport QGISectionLine : public QGIDecoration
{
    using inherited = QGIDecoration;
public:
    explicit QGISectionLine();
    ~QGISectionLine() override;

    enum {Type = QGraphicsItem::UserType + 172};
    int type() const override { return Type;}
    QPainterPath shape() const override;
    void draw() override;
    /// Whether \a item is one of the arrows, a head or its stem: a click on
    /// one flips the section, and a double-click there edits nothing
    /// (registers 658, 608)
    bool isArrowPart(const QGraphicsItem *item) const { return arrowOf(item) != 0; }

    void setEnds(const Base::Vector3d &l1, const Base::Vector3d &l2);
    void setEnds(const QPointF &start, const QPointF &end);
    void setBounds(double x1, double y1, double x2, double y2);
    void setPath(const QPainterPath& path);
    void setSymbol(char* sym);
    void setDirection(double xDir, double yDir);
    void setDirection(const Base::Vector3d &dir);
    void setArrowDirections(const Base::Vector3d &dir1, const Base::Vector3d &dir2);
    void setFont(QFont f, double fsize);
    void setSectionColor(const QColor &c);
    void setPathMode(bool mode) { m_pathMode = mode; }
    bool pathMode() { return m_pathMode; }
    void setChangePoints(const TechDraw::ChangePointVector &changePoints);
    void clearChangePoints();
    void setInteractive(bool enable, bool movable);
    void setLinePen(QPen isoPen);

    void setSymbolOffsets(const QPointF &p1, const QPointF &p2);

protected:
    /** The symbols' offsets from where they are drawn; stored in the view
     * provider -- one step, at a drag's release -- only when \a store */
    void updateSymbolOffset(bool store);
    void calcSymbolPos(QPointF &symPos1, QPointF &symPos2);
    void setPrettyNormal() override;
    void setPrettyPre() override;
    void setPrettySel() override;
    void setupEventFilter() override;
    bool sceneEventFilter(QGraphicsItem *watched, QEvent *event) override;
    void onItemMoved(QGraphicsItem *item, QPointF &oldPos, QGraphicsSceneMouseEvent *) override;
    bool canAbortDrag(QGraphicsItem *item) const override;
    void onDragAborted(QGraphicsItem *item) override;
    QColor getSectionColor();
    void makeSectionLine();
    void makeExtensionLine();
    void makeArrows();
    void makeArrowsTrad();
    void makeArrowsISO();
    void makeSymbols();
    void makeChangePointMarks();
    void setTools();
    int  getPrefSectionStandard();
    void extensionEndsISO();
    void extensionEndsTrad();
    double getArrowRotation(const Base::Vector3d &arrowDir);
    QPointF getArrowPosition(const Base::Vector3d &arrowDir, const QPointF &refPoint);
    void clearChangePointMarks();

private:
    const char*        m_symbol;
    QGIEdge          * m_line;
    QGIEdge          * m_extend1;   // the first arrow's stem
    QGIEdge          * m_extend2;
    QGIArrow*          m_arrow1;
    QGIArrow*          m_arrow2;
    QPointF            m_symbolOffset1;
    QPointF            m_symbolOffset2;
    QGCustomText*      m_symbol1;
    QGCustomText*      m_symbol2;
    QPointF            m_start;         //start of section line
    QPointF            m_end;           //end of section line
    Base::Vector3d     m_arrowDir;
    std::string        m_symFontName;
    QFont              m_symFont;
    double             m_symSize;
    double             m_arrowSize;
    double             m_extLen;
    QPointF            m_beginExt1;     //start of extension line 1
    QPointF            m_endExt1;       //end of extension line 1
    QPointF            m_beginExt2;     //start of extension line 2
    QPointF            m_endExt2;       //end of extension line 1
    bool               m_pathMode;      //use external path for line
    int                m_arrowMode;     //0 = 1 direction for both arrows, 1 = direction for each arrow
    Base::Vector3d     m_arrowDir1;
    Base::Vector3d     m_arrowDir2;
    QPointF            m_arrowPos1;
    QPointF            m_arrowPos2;
    std::vector<QGIEdge*> m_changePointMarks;
    TechDraw::ChangePointVector m_changePointData;
    bool               m_movablePoints = false;
    bool               m_interactive = false;
    // A change point mark being dragged, and the points as they were
    // when the drag began: a press and release with no drag between
    // them puts them back (onItemMoved).
    bool               m_markDragging = false;
    TechDraw::ChangePointVector m_changePointsAtPress;
    // The press on the line or a mark: since when, and whether it is a
    // drag yet (isDrag).
    QElapsedTimer      m_pressTimer;
    bool               m_dragStarted = false;
    bool isDrag(const QGraphicsSceneMouseEvent *ev);
    bool isChangePointMark(const QGraphicsItem *item) const;
    void followChangePoints();

    // An arrow clicked flips the section; the line's own menu (register
    // 658). The arrow pressed, till its release.
    // An arrow is its head and its stem, by number: 1, 2, 0 for none.
    int                m_arrowPressed = 0;
    // the arrow under the pointer, lit alone; its hint shown
    int                m_arrowHovered = 0;
    bool               m_flipHintShown = false;
    std::vector<QGraphicsItem*> arrowParts() const;
    int arrowOf(const QGraphicsItem *item) const;
    void prettyArrow(int arrow);
    bool arrowEvent(QGraphicsItem *watched, QEvent *event);
    void flipSection();
    void showContextMenu(QGraphicsSceneContextMenuEvent *ev);
    // The line dragged: its base view aimed at (its dots shown with the
    // page's frames hidden), what the page has under the pointer
    // preselected by the drag itself, and the line moved across to pass
    // through it -- held Alt, a free move (registers 428, PageSnap).
    bool               m_snapDrag = false;
    // what the drag preselected, by its names: an item may go with a redraw
    std::string        m_snapDoc, m_snapObj, m_snapSub;
    // where the line was when the drag began: it moves across from there
    QPointF            m_snapFrom;
    // the base view's outline across the line, along the section's normal,
    // read when the drag began: a plane on either end only touches the
    // part and cuts nothing, so the drag does not snap there (register 489)
    bool               m_outlineKnown = false;
    double             m_outlineLow = 0.0;
    double             m_outlineHigh = 0.0;
    void readOutline();
    bool onOutline(const QPointF &parentPoint) const;
    QPointF sectionNormal() const;
    void snapDragStart();
    void snapDragMove(QGraphicsSceneMouseEvent *ev);
    void snapDragEnd();
    void snapPreselect(QGraphicsItem *item, const QPointF &scenePos);
};

}

#endif // TECHDRAWGUI_QGISECTIONLINE_H
