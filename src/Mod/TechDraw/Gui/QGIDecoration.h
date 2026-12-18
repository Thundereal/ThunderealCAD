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

#ifndef DRAWINGGUI_QGIDECORATION_H
#define DRAWINGGUI_QGIDECORATION_H

#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QBrush>
#include <QGraphicsItemGroup>
#include <QPen>


QT_BEGIN_NAMESPACE
class QPainter;
class QStyleOptionGraphicsItem;
QT_END_NAMESPACE

#include <App/DocumentObserver.h>
#include <Base/Parameter.h>
#include <Base/Console.h>
#include <Base/Vector3D.h>
#include <Base/Tools.h>
#include <Gui/Application.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

namespace TechDrawGui
{

#define DECORNODRAG 0
#define DECORDRAGSTARTED 1
#define DECORDRAGGING 2

class TechDrawGuiExport QGIDecoration : public QGraphicsItemGroup
{
    using inherited = QGraphicsItemGroup;
public:
    explicit QGIDecoration();
    ~QGIDecoration() override;
    enum {Type = QGraphicsItem::UserType + 173};
    int type() const override { return Type;}

    QRectF boundingRect() const override;
    QPainterPath shape() const override;
    void paint(QPainter * painter,
               const QStyleOptionGraphicsItem * option,
               QWidget * widget = nullptr ) override;
    virtual void draw();

    // Mouse handling
    void mousePressEvent(QGraphicsSceneMouseEvent *event) override;
    void mouseMoveEvent(QGraphicsSceneMouseEvent *event) override;
    void mouseReleaseEvent(QGraphicsSceneMouseEvent *event) override;

    virtual void onDragFinished();

    void setWidth(double w);
    double getWidth() { return m_width; }
    void setStyle(Qt::PenStyle s);
    void setColor(QColor c);
    QColor getColor() { return m_colNormal; }
    void setFill(Qt::BrushStyle bs) { m_brushCurrent = bs; }
    void makeMark(double x, double y);
    void makeMark(Base::Vector3d v);

    void setFeature(App::DocumentObject *feature);
    App::DocumentObject *getFeature() const;

    template<class T>
    T *getFeatureAs() const {
        return Base::freecad_dynamic_cast<T>(getFeature());
    }

    template<class T>
    T *getFeatureViewProvider() const {
        return Base::freecad_dynamic_cast<T>(
                Gui::Application::Instance->getViewProvider(getFeature()));
    }

    const App::DocumentObjectT & getFeatureT() const { return m_feature; }

    virtual void setPreselect(bool enable);

protected:
    void addMovableItem(QGraphicsItem *item);
    void removeMovableItem(QGraphicsItem *item);
    //! \a item a part whose hover is the whole decoration's: the mouse over
    //! it lights every part and names what the decoration makes in the
    //! status bar (register 608). A movable item is one already.
    void addHoverPart(QGraphicsItem *item);
    //! \a item, about to go, no longer a hover part
    void removeHoverPart(QGraphicsItem *item);
    void clearMovableItems();
    virtual void onItemMoved(QGraphicsItem *item, QPointF &oldPos, QGraphicsSceneMouseEvent *);

    //! Esc or another mouse button aborts a drag (Gui::DragAbort,
    //! docs/DragAbort.md): whether this item's drag -- the move proxy, or a
    //! movable item -- can be put back as it was at the press. One that
    //! writes as it goes cannot be, and is not registered.
    virtual bool canAbortDrag(QGraphicsItem *item) const;
    //! the drag aborted, the item put back where it was at the press: what
    //! else it changed goes back too. Nothing is written.
    virtual void onDragAborted(QGraphicsItem *item);
    //! whether the item pressed has moved since its press: a release of
    //! one that has not is a click, which stores nothing
    bool hasDragMoved() const { return m_dragHasMoved; }

    bool sceneEventFilter(QGraphicsItem *watched, QEvent *event) override;
    QVariant itemChange(GraphicsItemChange change, const QVariant &value) override;
    void hoverEnterEvent(QGraphicsSceneHoverEvent *event) override;
    void hoverLeaveEvent(QGraphicsSceneHoverEvent *event) override;
    virtual void setPrettyNormal() {}
    virtual void setPrettyPre() {}
    virtual void setPrettySel() {}
    virtual void setupEventFilter();

    virtual QColor prefNormalColor();
    virtual QColor prefPreColor();
    virtual QColor prefSelectColor();

    QPen m_pen;
    QBrush m_brush;
    QColor m_colCurrent;
    QColor m_colNormal;
    double m_width;
    Qt::PenStyle m_styleCurrent;
    Qt::BrushStyle m_brushCurrent;
    App::DocumentObjectT m_feature;

    int m_dragState;
    QGraphicsItem *m_moveProxy = nullptr;
    bool m_filterInstalled = false;
    bool m_hasHover = false;

    std::unordered_map<QGraphicsItem*, QPointF> m_moveableItems;
    std::unordered_set<QGraphicsItem*> m_hoverParts;
    QPointF m_oldPos;

private:
    void dragPressed(QGraphicsItem *item);
    void dragMoved(QGraphicsItem *item);
    void dragEnded();
    void abortDrag();
    /// A part's drag (a section line's end mark, a symbol): the selected
    /// movable items it is inside are not movable meanwhile. Qt moves a
    /// selected movable ancestor of a dragged item instead of the item, so
    /// with the section line selected -- clicked, or left so by a drag Esc
    /// aborted -- a mark's drag moved the whole line, and the turn worked
    /// out from the mark came out a quarter turn (register 669).
    void holdAncestors(QGraphicsItem *item);
    void releaseAncestors();
    /// What Qt keeps of a move until its release, let go of: an aborted
    /// drag's release never reaches Qt (register 669)
    static void forgetQtMove(QGraphicsScene *scene);

    // the item pressed, where it was then, and the drag's registration once
    // it moved (Gui::DragAbort)
    QGraphicsItem *m_dragItem = nullptr;
    // what holdAncestors() made not movable; each an ancestor, so alive while
    // this is
    std::vector<QGraphicsItem*> m_heldMovable;
    QPointF m_dragStart;
    quint64 m_dragToken = 0;
    bool m_dragHasMoved = false;

private:
    bool m_busy = false;
};

}
#endif
