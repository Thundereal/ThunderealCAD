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

#ifndef DRAWINGGUI_QGRAPHICSITEMVIEW_H
#define DRAWINGGUI_QGRAPHICSITEMVIEW_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <string>

#include <fastsignals/signal.h>

#include <QColor>
#include <QFont>
#include <QGraphicsItemGroup>
#include <QImage>
#include <QObject>
#include <QTransform>
#include <QPen>
#include <QPointF>
#include <QPointer>
#include <vector>

#include <Base/Parameter.h>
#include <Base/Vector3D.h>

#include "HoverHolder.h"

QT_BEGIN_NAMESPACE
class QGraphicsScene;
class QGraphicsSceneMouseEvent;
QT_END_NAMESPACE

namespace App
{
class DocumentObject;
}

namespace Gui
{
class ViewProvider;
}

namespace TechDraw
{
class DrawView;
class DrawViewPart;
class DrawViewSection;
}

namespace TechDrawGui
{
class QGSPage;
class QGVPage;
class ViewProviderPage;
class QGCustomBorder;
class QGCustomLabel;
class QGCustomText;
class QGICaption;
class MDIViewPage;
class QGIViewClip;
class QGCustomImage;
class QGTracker;
class QGIVertex;

class TechDrawGuiExport  QGIView : public QObject, public QGraphicsItemGroup, public HoverHolder
{
    using inherited = QGraphicsItemGroup;
    Q_OBJECT
public:
    QGIView();
    ~QGIView() override;

    enum {Type = QGraphicsItem::UserType + 101};
    int type() const override { return Type;}
    QRectF boundingRect() const override;
    /** Where a click or the pointer picks the view. Its whole frame, or,
     * for a view that passes clicks (passesClicks()), its frame's line --
     * a band along it, while the frame is shown -- its label and its
     * caption: its lines and faces are picked themselves, and a click on
     * the rest goes through to what is under it (docs/HandsOnQueue.md
     * entries 149 and 155)
     */
    QPainterPath shape() const override;
    /** shape(), and for a view that picks by its content
     * (picksByContent()) wherever that is drawn: "anything non transparent
     * should register click" (entry 155). Qt asks this for a point.
     */
    bool contains(const QPointF& point) const override;
    /// The same for a press or the pointer: Qt picks an item at a point
    /// by a pixel-sized path, through this, not contains()
    bool collidesWithPath(const QPainterPath& path,
                          Qt::ItemSelectionMode mode = Qt::IntersectsItemShape) const override;
    void paint( QPainter *painter,
                        const QStyleOptionGraphicsItem *option,
                        QWidget *widget = nullptr ) override;

    const char *      getViewName() const;
    const std::string getViewNameAsString() const;
    void setViewFeature(TechDraw::DrawView *obj);
    TechDraw::DrawView * getViewObject() const;
    MDIViewPage* getMDIViewPage() const;

    double getScale();

    void hideFrame();               //used by derived classes that don't display a frame

    virtual bool getFrameState();
    /// getFrameState() of \a dv's item, asked of the view itself: the
    /// page's frames, or with them hidden whether anything of the view is
    /// selected. What the page renderer feeds a view's dots and centre
    /// marks by, as Qt draws them (register 373).
    static bool frameStateOf(TechDraw::DrawView* dv);
    /// Whether anything of \a dv -- of its projection group, for a group's
    /// view -- is selected: with the page's frames hidden, its frame shows
    /// then (getFrameState(), docs/HandsOnQueue.md entry 155)
    static bool selectionInside(TechDraw::DrawView* dv);
    /** \a dv's frame, with its vertex dots, shown as if the page's frames
     * were on while \a on, whatever the selection: a pick that waits on the
     * view's elements (ReattachPicker), which a dot not shown leaves
     * unpickable. \a fullName is the view's DocumentObject::getFullName(),
     * so that a hold can be let go of with the view gone. Counted: each
     * hold let go of once. Redraws the view's frame and dots.
     */
    static void holdFrame(const std::string& fullName, bool on);
    /// The view the pointer is in -- inside its region(), held while a drag
    /// has the mouse (QGVPage::aimAt): with the page's frames hidden it
    /// shows its dots and centre marks, not its frame or label, so they can
    /// be seen, highlighted and snapped to anywhere -- the cosmetic point
    /// mode, a section line's drag -- with nothing of their own (register
    /// 469). One at a time; null clears it. Whether it changed.
    static bool setAimed(TechDraw::DrawView* dv);
    static bool isAimed(const TechDraw::DrawView* dv);
    /// Whether \a dv's dots and centre marks show: its frame state
    /// (frameStateOf()), or the pointer in it (setAimed()). What Qt and
    /// the page renderer show them by.
    static bool dotsShownOf(TechDraw::DrawView* dv);
    /// The view's region in its own coordinates: the rectangle its frame is
    /// drawn at but for the label -- its drawn content and vertex dots, and
    /// the frame's margin -- whether the frame shows or not. Worked out
    /// again after drawBorder() ran.
    QRectF region() const;

    /// The document, object and element a scene item stands for, as a click
    /// on it selects them: a view, an edge, vertex or face of one ("Edge3"),
    /// a dimension by its label or lines. False for an item that is none.
    static bool selectionNameOf(const QGraphicsItem* item, std::string& docName,
                                std::string& objName, std::string& subName);
    /// The mouse over \a item: Gui::Selection's preselection, as the 3D view's
    /// hover makes it, so the status bar names what is under the mouse
    /// without selecting it (the reporter, 2026-11-26). \a scenePos is where.
    static void preselectItem(const QGraphicsItem* item, const QPointF& scenePos);
    /// The mouse off \a item: the preselection removed, if it is still its
    static void unpreselectItem(const QGraphicsItem* item);
    /// What Qt keeps of a move until its release, let go of: an aborted
    /// drag's release is taken by Gui::DragAbort and never reaches Qt
    /// (registers 669, 674)
    static void forgetQtMove(QGraphicsScene* scene);
    /// Whether the scene is setting the preselection now: the page leaves
    /// alone the lighting its items do themselves (MDIViewPage)
    static bool preselectingFromScene();
    /// What a double-click on \a item edits (register 608): a section's,
    /// a complex section's or a detail's view by its frame, label or faces;
    /// a projection group by one of its views; a section line or a detail
    /// highlight by any of its parts; a balloon, a leader or a weld symbol
    /// by any of its parts; a hatched face by its hatch. Null where the
    /// double-click opens no panel, or the item opens its own (a dimension,
    /// an annotation, a view's edges and vertexes).
    static App::DocumentObject* editTargetOf(const QGraphicsItem* item);
    /// \a obj's panel, as a double-click in the tree opens it: its view
    /// provider's doubleClicked(), which lets go of a panel already open
    /// first (ViewProviderDrawingView::makeWayForEdit)
    static bool openEditOf(App::DocumentObject* obj);

    virtual void toggleCache(bool state);
    virtual void updateView(bool update = false);
    virtual void drawBorder();
    virtual void isVisible(bool state);
    virtual bool isVisible();

    virtual bool getGroupSelection();
    virtual void setGroupSelection(bool isSelected);
    virtual void setGroupSelection(bool isSelected, const std::vector<std::string> &subNames);

    virtual void draw();
    virtual void drawCaption();
    virtual void rotateView();
    void makeMark(double xPos, double yPos, QColor color = Qt::red);
    void makeMark(Base::Vector3d pos, QColor color = Qt::red);
    void makeMark(QPointF pos, QColor color = Qt::red);

    //! the child items of type T whose projection index is in indexes.
    //! explicitly instantiated for QGIVertex* and QGIEdge* in QGIView.cpp.
    template <typename T>
    std::vector<T> getObjects(const std::vector<int>& indexes);


    /** Methods to ensure that Y-Coordinates are orientated correctly.
     * @{ */
    void setPosition(qreal xPos, qreal yPos);
    inline qreal getY() { return y() * -1; }
    bool isInnerView() const { return m_innerView; }
    void isInnerView(bool state) { m_innerView = state; }
    //! while set, moving the item does not write its place back to X and Y
    //! (a collection handing the item over keeps it where it was on screen)
    void blockPositionWriteBack(bool state) { m_blockWriteBack = state; }
    QGIViewClip* getClipGroup();


    void alignTo(QGraphicsItem*, const QString &alignment);

    QColor prefNormalColor(); //preference
    QColor getNormalColor() { return m_colNormal; }  //current setting
    void setNormalColor(QColor color) { m_colNormal = color; }
    QColor getPreColor();     //preference
    QColor getSelectColor();  //preference
    QColor getCurrentColor() { return m_colCurrent; }
    void setCurrentColor(QColor color)  {m_colCurrent = color; }
    QColor getSettingColor() { return m_colSetting; }
    void   setSettingColor(QColor color) { m_colSetting = color; }

    virtual void setStack(int z);
    virtual void setStackFromVP();

    static Gui::ViewProvider* getViewProvider(App::DocumentObject* obj);
    static ViewProviderPage* getViewProviderPage(TechDraw::DrawView* dView);

    /// align this view with another while it is dragged (Snap View Alignment)
    void snapPosition(QPointF& position);
    void snapSectionView(const TechDraw::DrawViewSection* sectionView, QPointF& position);
    static bool isProjGroupItem(TechDraw::DrawViewPart* item);
    static Base::Vector3d projItemPagePos(TechDraw::DrawViewPart* item);

    static int calculateFontPixelSize(double sizeInMillimetres);
    static int calculateFontPixelWidth(const QFont &font);
    static const double DefaultFontSizeInMM;

    static QString getPrefFont();
    static double getPrefFontSize();
    static double getDimFontSize();
    QFont getFont() { return m_font; };
    void setFont(QFont font) { m_font = font; }

    static int exactFontSize(std::string fontFamily, double nominalSize);

    virtual void removeChild(QGIView* child);

    virtual void addArbitraryItem(QGraphicsItem* qgi);

    // Mouse handling
    void mousePressEvent(QGraphicsSceneMouseEvent *event) override;
    void mouseMoveEvent(QGraphicsSceneMouseEvent *event) override;
    void mouseReleaseEvent(QGraphicsSceneMouseEvent *event) override;

    virtual void setPreselect(bool enable=true);
    bool holdsHover() const override { return m_hasHover; }

public Q_SLOTS:
    virtual void onSourceChange(TechDraw::DrawView* newParent);

protected:
    QGIView* getQGIVByName(std::string name);

    QVariant itemChange(GraphicsItemChange change, const QVariant &value) override;
    virtual void dragFinished();
    /** A drag of the view writes its X/Y on every move (itemChange), and
     * the same for every selected view moved with it: one named step,
     * "Drag view", opened before the first write and committed at the
     * release, puts them all back in one undo (register 329). Nothing is
     * opened while another step is open: the drag joins it. */
    void openDragStep();
    void closeDragStep();
    /** Esc or another mouse button during the drag aborts it
     * (Gui::DragAbort, docs/DragAbort.md): registered at the first move,
     * with where each moved view was, its X/Y, and whether it was touched */
    void beginDragAbort();
    void abortDrag();

    // Preselection events:
    void hoverEnterEvent(QGraphicsSceneHoverEvent *event) final;
    void hoverLeaveEvent(QGraphicsSceneHoverEvent *event) final;
    virtual QRectF customChildrenBoundingRect() const;
    void dumpRect(const char* text, QRectF rect);
    /// Whether a click on the view's empty inside goes through (shape())
    virtual bool passesClicks() const { return false; }
    /// Whether, passing clicks, the view is picked where its content --
    /// its items but the frame, label, caption and lock -- is drawn
    /// (contains()); a part view's are picked themselves
    virtual bool picksByContent() const { return false; }
    /// Forget what contains() found drawn: the content changed
    void dropOpaqueMask() { m_opaqueMask = QImage(); }

    Base::Reference<ParameterGrp> getParmGroupCol();

private:
    TechDraw::DrawView *viewObj;
    std::string viewName;

    QHash<QString, QGraphicsItem*> alignHash;
    bool m_innerView;                                                  //View is inside another View
    bool m_blockWriteBack{false};
    bool m_multiselectActivated;
    int m_dragStep = 0;     ///< the "Drag view" step this view's drag opened
    quint64 m_dragToken = 0;  ///< the drag's Gui::DragAbort registration
    struct DragStart
    {
        QPointer<QGIView> item;
        QPointF pos;
        double x = 0.0;
        double y = 0.0;
        bool touched = false;
    };
    std::vector<DragStart> m_dragStarts;
    bool m_dragDocModified = false;  ///< the document's modified flag at the press
    /// a mouse drag of this view alone is moving it: only such a move snaps
    /// (a position set from the view's X/Y, typed or by a script, never does)
    bool m_snapDrag = false;
    bool m_snapFree = false;  ///< the drag holds the free key (PageSnap)

    QPen m_pen;
    QBrush m_brush;
    QColor m_colCurrent;
    QColor m_colNormal;
    QColor m_colPre;
    QColor m_colSel;
    QColor m_colSetting;
    QFont m_font;
    QGCustomLabel* m_label;
    QGCustomBorder* m_border;
    QGICaption* m_caption;
    QGCustomImage* m_lock;
    QPen m_decorPen;
    double m_lockWidth;
    double m_lockHeight;
    int m_zOrder;
    bool m_hasHover = false;
    mutable QRectF m_region;  ///< region(), while m_regionValid
    mutable bool m_regionValid = false;

    /// Whether the content is drawn at a point of the view (contains())
    bool opaqueAt(const QPointF& point) const;
    /// How much of the page a pixel of the screen covers (QGSPage::pixelSize)
    double pixelOnPage() const;
    /// What of the content is drawn, painted once and kept until the view
    /// draws again (dropOpaqueMask()), and the map from the view's
    /// coordinates to its pixels
    mutable QImage m_opaqueMask;
    mutable QTransform m_opaqueMap;
    mutable double m_opaqueScale = 1.0;
};

} // namespace

#endif // DRAWINGGUI_QGRAPHICSITEMVIEW_H
