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

#ifndef DRAWINGGUI_QGRAPHICSITEMVIEWDIMENSION_H
#define DRAWINGGUI_QGRAPHICSITEMVIEWDIMENSION_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <QColor>
#include <QFont>
#include <QGraphicsItem>
#include <QGraphicsObject>
#include <QStyleOptionGraphicsItem>

#include <memory>

#include <Base/Vector3D.h>
#include <Mod/TechDraw/App/DimensionGeometry.h>

#include "QGCustomText.h"
#include "QGIView.h"
#include "Rez.h"


namespace TechDraw {
class DrawViewDimension;
}

namespace TechDraw {
class BaseGeom;
class AOC;
}

namespace TechDrawGui
{
class QGCustomText;
class QGIArrow;
class QGIDimLines;
class QGIViewDimension;
class QGCustomSvg;
class ViewProviderDimension;

class QGIDatumLabel : public QGraphicsObject, public HoverHolder
{
Q_OBJECT

public:
    QGIDatumLabel();
    ~QGIDatumLabel() override = default;
    bool holdsHover() const override { return m_hasHover; }

    enum {Type = QGraphicsItem::UserType + 107};
    int type() const override { return Type;}

    QRectF boundingRect() const override;
    void mouseReleaseEvent(QGraphicsSceneMouseEvent *event) override;
    void paint( QPainter *painter,
                        const QStyleOptionGraphicsItem *option,
                        QWidget *widget = nullptr ) override;
    void setLabelCenter();
    void setPosFromCenter(const double &xCenter, const double &yCenter);
    double X() const { return posX; }
    double Y() const { return posY; }              //minus posY?

    void setFont(QFont font);
    QFont getFont() const { return m_dimText->font(); }
    void setDimString(QString text);
    void setDimString(QString text, qreal maxWidth);
    void setUnitString(QString text);
    void setToleranceString();
    void setPrettySel();
    void setPrettyPre();
    void setPrettyNormal();
    /// The text items in \a state (PRE, SEL or NORMAL), telling no one: the
    /// dimension's own pretty states carry the label (entry 218)
    void showPretty(int state);
    void setColor(QColor color);

    QGCustomText* getDimText() { return m_dimText; }
    void setDimText(QGCustomText* newText) { m_dimText = newText; }
    QGCustomText* getTolTextOver() { return m_tolTextOver; }
    void setTolTextOver(QGCustomText* newTol) { m_tolTextOver = newTol; }
    QGCustomText* getTolTextUnder() { return m_tolTextUnder; }
    void setTolTextUnder(QGCustomText* newTol) { m_tolTextOver = newTol; }

    double getTolAdjust();

    bool isFramed() const { return m_isFramed; }
    void setFramed(bool framed) { m_isFramed = framed; }

    double getLineWidth() const { return m_lineWidth; }
    void setLineWidth(double lineWidth) { m_lineWidth = lineWidth; }
    void setQDim(QGIViewDimension* qDim) { parent = qDim;}

Q_SIGNALS:
    void setPretty(int state);
    void dragging(bool);
    void hover(bool state);
    void selected(bool state);
    void dragFinished();

protected:
    QVariant itemChange(GraphicsItemChange change, const QVariant &value) override;
    void mousePressEvent(QGraphicsSceneMouseEvent *event) override;
    void hoverEnterEvent(QGraphicsSceneHoverEvent *event) override;
    void hoverLeaveEvent(QGraphicsSceneHoverEvent *event) override;
    void mouseDoubleClickEvent(QGraphicsSceneMouseEvent* event) override;
    void mouseMoveEvent(QGraphicsSceneMouseEvent* event) override;

    int getPrecision();

    bool getVerticalSep() const { return verticalSep; }
    void setVerticalSep(bool sep) { verticalSep = sep; }
    std::vector<int> getSeps() const { return seps; }
    void setSeps(std::vector<int> newSeps) { seps = newSeps; }

private:
    bool verticalSep;
    //! the pointer over it (HoverHolder)
    bool m_hasHover = false;
    std::vector<int> seps;

    QGIViewDimension* parent;

    QGCustomText* m_dimText;
    QGCustomText* m_tolTextOver;
    QGCustomText* m_tolTextUnder;
    QGCustomText* m_unitText;
    QColor m_colNormal;
    bool m_ctrl;

    double posX;
    double posY;

    bool m_isFramed;
    double m_lineWidth;

    int m_dragState;

    /// snap the text's place while it is dragged (Allow Snap)
    void snapPosition(QPointF& pos);
    /// Esc or another mouse button: the text back at the press
    void abortDrag();
    bool m_snapDrag = false;   ///< a mouse drag of the text is moving it
    bool m_snapFree = false;   ///< the drag holds the free key (PageSnap)
    QPointF m_dragStartPos;    ///< the text's place at the press
    quint64 m_dragToken = 0;   ///< the drag's Gui::DragAbort registration
};

//! An area dimension's leader end, shown while the dimension is selected and
//! dragged to move it (upstream bab487435e's AreaLeaderPoint). It moves
//! itself -- not a Qt movable item, which would take the selected label along
//! -- and stays on the face. Nothing is written until the release; Esc or
//! another button puts it back (docs/DragAbort.md).
class QGIAreaLeaderHandle : public QGraphicsObject
{
    Q_OBJECT

public:
    QGIAreaLeaderHandle();
    ~QGIAreaLeaderHandle() override;

    enum {Type = QGraphicsItem::UserType + 181};
    int type() const override { return Type; }

    QRectF boundingRect() const override;
    void paint(QPainter* painter, const QStyleOptionGraphicsItem* option,
               QWidget* widget = nullptr) override;

    //! placed by the dimension's drawing, telling no one
    void place(const QPointF& centre);
    bool isDragging() const { return m_dragging; }
    void setColor(const QColor& color) { m_color = color; update(); }
    void setLineWidth(double width) { m_lineWidth = width; update(); }

Q_SIGNALS:
    void dragging();
    void dragFinished();
    void dragAborted();

protected:
    void mousePressEvent(QGraphicsSceneMouseEvent* event) override;
    void mouseMoveEvent(QGraphicsSceneMouseEvent* event) override;
    void mouseReleaseEvent(QGraphicsSceneMouseEvent* event) override;

private:
    void abortDrag();

    bool m_pressed = false;
    bool m_dragging = false;
    QPointF m_dragStart;
    quint64 m_dragToken = 0;
    QColor m_color;
    double m_lineWidth = 1.0;
};

//*******************************************************************

class TechDrawGuiExport QGIViewDimension : public QGIView
{
    Q_OBJECT

public:
    enum {Type = QGraphicsItem::UserType + 106};

    QGIViewDimension();
    ~QGIViewDimension() override = default;

    void setViewPartFeature(TechDraw::DrawViewDimension *obj);
    int type() const override { return Type;}
    QRectF boundingRect() const override;
    /** Where it draws -- its label, its lines and its arrows -- and not the
     * whole rectangle around them: that lay over the view's edges, which
     * then took no click (docs/HandsOnQueue.md entry 148). A press on the
     * lines or the arrows selects the dimension, as one on the label does.
     */
    QPainterPath shape() const override;
    void paint( QPainter * painter,
                        const QStyleOptionGraphicsItem * option,
                        QWidget * widget = nullptr ) override;

    void drawBorder() override;
    void updateView(bool update = false) override;
    /// The dimension's edit, started from the page: a double click on its
    /// label, or on its lines, arrows, extension lines and reference flag
    /// (register 322). One path: ViewProviderDimension::startEdit().
    void startEditFromPage();
    /** Whether it was last drawn as in error: its last good drawing in the
     * error colour, or where there is none, a "?" at its label
     * (docs/TechDrawErrors.md 4)
     */
    bool drawnInError() const { return m_drawnInError; }
    //! the colour a dimension in error is drawn in (DimensionErrorColor)
    static QColor errorColor();
    QColor prefNormalColor();
    QString getLabelText();
    void setPrettyPre();
    void setPrettySel();
    void setPrettyNormal();

    bool getGroupSelection() override;
    void setGroupSelection(bool isSelected) override;
    virtual QGIDatumLabel* getDatumLabel() const { return datumLabel; }

    /** Where its text stands as it is drawn, in mm on paper, y up, for one who
     * places it by its line (register 990)
     */
    struct TextPlace
    {
        //! the middle of the label from the place the dimension gives it (X, Y):
        //! that is no middle of what the label draws
        Base::Vector2d middle;
        //! how far under that middle its line runs, across the line
        double above = 0.0;
        //! where the text stays level and a leader goes to it: how far beside its
        //! middle that begins; 0 where the text goes along its line
        double reach = 0.0;
    };
    TextPlace textPlace() const;

    void setNormalColorAll();
    TechDraw::DrawViewDimension* getDimFeat() { return dvDimension; }

    void setPreselect(bool enable) override;
    //! its own hover, or its view's (QGIView)
    bool holdsHover() const override { return hasHover || QGIView::holdsHover(); }
    /** Whether it takes the mouse: not while a page tool picks (upstream's
     * setSelectability), so a click on it reaches the edge under it, and a
     * tool's preview, following the mouse, does not take the placing click.
     */
    void setPickable(bool pickable);

public Q_SLOTS:
    void onPrettyChanged(int state);
    void datumLabelDragged(bool ctrl);
    void datumLabelDragFinished();
    void leaderHandleDragged();
    void leaderHandleDragFinished();
    void leaderHandleDragAborted();
    void select(bool state);
    void hover(bool state);
    void updateDim();

protected:
    void mousePressEvent( QGraphicsSceneMouseEvent * event) override;
    void mouseDoubleClickEvent(QGraphicsSceneMouseEvent* event) override;
    void mouseMoveEvent( QGraphicsSceneMouseEvent * event) override;
    void mouseReleaseEvent( QGraphicsSceneMouseEvent * event) override;
    void hoverMoveEvent(QGraphicsSceneHoverEvent* event) override;

    static double getAnglePlacementFactor(double testAngle, double endAngle, double startRotation);
    static int compareAngleStraightness(double straightAngle, double leftAngle, double rightAngle,
                                        double leftStrikeFactor, double rightStrikeFactor);

    static double getIsoStandardLinePlacement(double labelAngle);
    Base::Vector2d getIsoRefOutsetPoint(const Base::BoundBox2d &labelRectangle, bool right) const;
    Base::Vector2d getIsoRefJointPoint(const Base::BoundBox2d &labelRectangle, bool right) const;
    Base::Vector2d getAsmeRefOutsetPoint(const Base::BoundBox2d &labelRectangle, bool right) const;
    Base::Vector2d getAsmeRefJointPoint(const Base::BoundBox2d &labelRectangle, bool right) const;

    static Base::Vector2d computePerpendicularIntersection(const Base::Vector2d &linePoint,
                              const Base::Vector2d &perpendicularPoint, double lineAngle);
    static Base::Vector2d computeExtensionLinePoints(const Base::Vector2d &originPoint,
                              const Base::Vector2d &linePoint, double hintAngle,
                              double overhangSize, double gapSize, Base::Vector2d &startPoint);
    static double computeLineAndLabelAngles(const Base::Vector2d &rotationCenter, const Base::Vector2d &labelCenter,
                                            double lineLabelDistance, double &lineAngle, double &labelAngle);
    static double computeLineStrikeFactor(const Base::BoundBox2d &labelRectangle, const Base::Vector2d &lineOrigin,
                                          double lineAngle, const std::vector<std::pair<double, bool>> &drawMarking);
    static double computeArcStrikeFactor(const Base::BoundBox2d &labelRectangle, const Base::Vector2d &arcCenter,
                                         double arcRadius, const std::vector<std::pair<double, bool>> &drawMarking);

    static double normalizeStartPosition(double &startPosition, double &lineAngle);
    static double normalizeStartRotation(double &startRotation);
    bool constructDimensionLine(const Base::Vector2d &targetPoint, double lineAngle,
                                double startPosition, double jointPosition, const Base::BoundBox2d &labelRectangle,
                                int arrowCount, int standardStyle, bool flipArrows,
                                std::vector<std::pair<double, bool>> &outputMarking) const;
    bool constructDimensionArc(const Base::Vector2d &arcCenter, double arcRadius, double endAngle,
                               double startRotation, double handednessFactor, double jointRotation,
                               const Base::BoundBox2d &labelRectangle, int arrowCount, int standardStyle,
                               bool flipArrows, std::vector<std::pair<double, bool>> &outputMarking) const;

    void draw() override;

    void resetArrows() const;
    //! \a forcePoint: dots, whatever the arrow style (an area's leader end)
    void drawArrows(int count, const Base::Vector2d positions[], double angles[], bool flipped,
                    bool forcePoint = false) const;

    void drawSingleLine(QPainterPath &painterPath, const Base::Vector2d &lineOrigin, double lineAngle,
                        double startPosition, double endPosition) const;
    void drawMultiLine(QPainterPath &painterPath, const Base::Vector2d &lineOrigin, double lineAngle,
                       const std::vector<std::pair<double, bool>> &drawMarking) const;
    void drawSingleArc(QPainterPath &painterPath, const Base::Vector2d &arcCenter, double arcRadius,
                       double startAngle, double endAngle) const;
    void drawMultiArc(QPainterPath &painterPath, const Base::Vector2d &arcCenter, double arcRadius,
                      const std::vector<std::pair<double, bool>> &drawMarking) const;

    void drawDimensionLine(QPainterPath &painterPath, const Base::Vector2d &targetPoint, double lineAngle,
                           double startPosition, double jointPosition, const Base::BoundBox2d &labelRectangle,
                           int arrowCount, int standardStyle, bool flipArrows,
                           bool forcePoint = false) const;
    void drawDimensionArc(QPainterPath &painterPath, const Base::Vector2d &arcCenter, double arcRadius,
                          double endAngle, double startRotation, double jointAngle,
                          const Base::BoundBox2d &labelRectangle, int arrowCount,
                          int standardStyle, bool flipArrows) const;

    void drawDistanceExecutive(const Base::Vector2d &startPoint, const Base::Vector2d &endPoint, double lineAngle,
             const Base::BoundBox2d &labelRectangle, int standardStyle, int renderExtent, bool flipArrows) const;
    void drawDistanceOverride(const Base::Vector2d &startPoint, const Base::Vector2d &endPoint,
                              double lineAngle, const Base::BoundBox2d &labelRectangle,
                              int standardStyle, int renderExtent, bool flipArrows, double extensionAngle) const;

    void drawRadiusExecutive(const Base::Vector2d &centerPoint, const Base::Vector2d &midPoint, double radius,
                             double endAngle, double startRotation, const Base::BoundBox2d &labelRectangle,
                             double centerOverhang, int standardStyle, int renderExtent, bool flipArrow) const;

    void drawDistance(TechDraw::DrawViewDimension *dimension, ViewProviderDimension *viewProvider) const;
    void drawRadius(TechDraw::DrawViewDimension *dimension, ViewProviderDimension *viewProvider) const;
    void drawDiameter(TechDraw::DrawViewDimension *dimension, ViewProviderDimension *viewProvider) const;
    void drawAngle(TechDraw::DrawViewDimension *dimension, ViewProviderDimension *viewProvider) const;
    //! upstream e33c983614: a leader from a point of the face to the label
    void drawArea(TechDraw::DrawViewDimension *dimension, ViewProviderDimension *viewProvider) const;
    void drawAreaExecutive(const Base::Vector2d &leaderEnd, const Base::BoundBox2d &labelRectangle,
                           int standardStyle, bool flipArrow) const;

    QVariant itemChange( GraphicsItemChange change,
                                 const QVariant &value ) override;
    virtual void setSvgPens();
    virtual void setPens();
    Base::Vector3d findIsoDir(Base::Vector3d ortho) const;
    Base::Vector3d findIsoExt(Base::Vector3d isoDir) const;
    QString getPrecision();

    void arrowPositionsToFeature(const Base::Vector2d positions[]) const;
    void makeMarkC(double xPos, double yPos, QColor color = Qt::red) const;

private:
    static inline Base::Vector2d fromQtApp(const Base::Vector3d &vec3) { return {vec3.x, -vec3.y}; }
    static inline Base::BoundBox2d fromQtGui(const QRectF &rect)
                                       { return { Rez::appX(rect.left()), -Rez::appX(rect.top()),
                                                  Rez::appX(rect.right()), -Rez::appX(rect.bottom()) }; }

    static inline QPointF toQtGui(const Base::Vector2d &vec2) { return {Rez::guiX(vec2.x), -Rez::guiX(vec2.y)}; }
    static inline QRectF toQtGui(const Base::BoundBox2d &rect)
                             { return {Rez::guiX(rect.MinX), -Rez::guiX(rect.MaxY),
                                       Rez::guiX(rect.Width()), Rez::guiX(rect.Height())}; }

    static double toDeg(double angle);
    static double toQtRad(double angle);
    static double toQtDeg(double angle);

    double getDefaultExtensionLineOverhang() const;
    double getDefaultArrowTailLength() const;
    double getDefaultIsoDimensionLineSpacing() const;
    double getIsoDimensionLineSpacing() const;
    double getDefaultIsoReferenceLineOverhang() const;
    double getDefaultAsmeHorizontalLeaderLength() const;

    TechDraw::DrawViewDimension *dvDimension;
    bool hasHover;
    QGIDatumLabel* datumLabel;                                         //dimension text
    QGIDimLines* dimLines;                                       //dimension lines + extension lines
    QGIArrow* aHead1;
    QGIArrow* aHead2;
    double m_lineWidth;

    QGCustomSvg* m_refFlag;
    bool m_drawnInError = false;
    //! in error, what it was last drawn as (DrawViewDimension::lastGoodDrawing());
    //! null when there is nothing to draw it from
    struct LastDrawn;
    std::shared_ptr<LastDrawn> m_lastDrawn;
    //! the points drawn: the dimension's, or in error its last drawing's
    TechDraw::pointPair linearPoints(TechDraw::DrawViewDimension* dimension) const;
    TechDraw::arcPoints arcPointsOf(TechDraw::DrawViewDimension* dimension) const;
    TechDraw::anglePoints anglePointsOf(TechDraw::DrawViewDimension* dimension) const;
    TechDraw::areaPoint areaPointOf(TechDraw::DrawViewDimension* dimension) const;
    //! where the leader ends with no point chosen, in the frame of fromQtApp()
    static Base::Vector2d defaultAreaLeaderEnd(const TechDraw::areaPoint& area,
                                               const Base::Vector2d& labelCentre);

    QGIAreaLeaderHandle* m_leaderHandle = nullptr;
    //! the leader end while the handle is dragged: where the handle last was
    //! on the face, in the frame of fromQtApp()
    mutable Base::Vector2d m_leaderEnd;
    mutable bool m_leaderEndValid = false;
    //! whether \a point, in the frame of fromQtApp(), is on the face measured
    bool onAreaFace(TechDraw::DrawViewDimension* dimension, const Base::Vector2d& point) const;
    void updateLeaderHandle();
};

} // namespace MDIViewPageGui

#endif // DRAWINGGUI_QGRAPHICSITEMVIEWDIMENSION_H
