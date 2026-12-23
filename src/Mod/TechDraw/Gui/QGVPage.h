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

#ifndef TECHDRAWGUI_QGVIEW_H
#define TECHDRAWGUI_QGVIEW_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <map>
#include <memory>
#include <set>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <QGraphicsView>
#include <QMenu>
#include <QPointer>

#include <memory>
#include <QLabel>
#include <QPainterPath>

#include <fastsignals/signal.h>

#include <Base/Type.h>

QT_BEGIN_NAMESPACE
class QMouseEvent;
class QOpenGLTextureBlitter;
class QTimer;
QT_END_NAMESPACE

namespace App
{
class DocumentObject;
}

namespace TechDraw
{
class DrawView;
class DrawViewPart;
class DrawProjGroup;
class DrawViewDimension;
class DrawPage;
class DrawTemplate;
class DrawViewAnnotation;
class DrawViewSymbol;
class DrawViewClip;
class DrawViewCollection;
class DrawViewSpreadsheet;
class DrawViewImage;
class DrawLeaderLine;
class DrawViewBalloon;
class DrawRichAnno;
class DrawWeldSymbol;
}// namespace TechDraw

namespace Render
{
class Page2D;
}

namespace Gui
{
class MDIView;
}

namespace TechDrawGui
{
class MDIViewPage;
class QGSPage;
class QGIView;
class QGIViewDimension;
class QGITemplate;
class ViewProviderPage;
class QGIViewBalloon;
class QGILeaderLine;
class QGIRichAnno;
class QGITile;
class QGVNavStyle;
class TechDrawHandler;

class TechDrawGuiExport QGVPage: public QGraphicsView
{
    Q_OBJECT
    /// What the last paint did with the scene's items while the backend
    /// draws the page: how many it left to the backend's layer, and how
    /// many Qt painted all the same (the ones the layer does not hold).
    /// Both 0 while Qt draws the page. For tests and for diagnosis.
    Q_PROPERTY(int vgItemsCovered READ vgItemsCovered)
    Q_PROPERTY(int vgItemsPainted READ vgItemsPainted)
    /// how many of the page's items Qt went through for the last paint:
    /// with IndirectPainting every one it handed to drawItems, covered or
    /// not; painted directly, every one its walk down from the top-level
    /// items reached, which stops at a view the layer holds (sec 40).
    /// For tests and for diagnosis.
    Q_PROPERTY(int vgItemsListed READ vgItemsListed)
    /// how many views the layer was fed again, in full or their state
    /// only, since the page view was made
    Q_PROPERTY(int vgViewFeeds READ vgViewFeeds)
    /// how many of those were of a view's geometry (in full): what a
    /// selection's highlight does not need
    Q_PROPERTY(int vgGeometryFeeds READ vgGeometryFeeds)
    /// how many views a change of selection marked to be fed their state
    /// again (vgSelectionChanged), since the page view was made
    Q_PROPERTY(int vgSelectionMarks READ vgSelectionMarks)

public:
    enum RendererType
    {
        Native,
        OpenGL,
        Image
    };

    QGVPage(ViewProviderPage* vpPage, QGSPage* scenePage, QWidget* parent = nullptr);
    ~QGVPage() override;

    void setRenderer(RendererType type = Native);
    void drawBackground(QPainter* painter, const QRectF& rect) override;

    /// Mark the vg page preview stale; the next repaint rebuilds the
    /// tracked view set and re-feeds everything.
    void invalidateVgPage() { m_vgPageStructure = 0; }
    int vgItemsCovered() const { return m_vgItemsCovered; }
    int vgItemsPainted() const { return m_vgItemsPainted; }
    int vgItemsListed() const;
    int vgViewFeeds() const { return m_vgViewFeeds; }
    int vgGeometryFeeds() const { return m_vgGeometryFeeds; }
    int vgSelectionMarks() const { return m_vgSelectionMarks; }
    /** The views' frame states may have changed -- the page's frames
     * toggled or switched quietly (print, export), or the selection
     * changed with them hidden: a view whose dots and centre marks were
     * fed for another frame state is fed again at the next paint, and
     * only that one (register 373).
     */
    void vgFrameStatesChanged();

    QGSPage* getScene() { return m_scene; }

    void startBalloonPlacing(TechDraw::DrawView* parent);
    void cancelBalloonPlacing();

    /** A tool that takes the page's mouse and keys until it ends (upstream
     * 26.3, register 541): the page owns it, and a tool running before it
     * ends. Middle-button navigation and the wheel stay the page's.
     */
    void activateHandler(TechDrawHandler* handler);
    //! the tool ends; deleted once the event that ended it is done
    void deactivateHandler();
    bool isHandlerActive() const { return m_toolHandler != nullptr; }
    //! opens the running tool's menu at \a viewportPos
    void showToolMenu(const QPoint& viewportPos);
    //! puts the running tool's entries for \a scenePos into \a menu, which is
    //! closed with the tool; false where no tool runs
    bool fillToolMenu(QMenu* menu, const QPointF& scenePos);
    //! the window the page is shown in (it may move to another: a page
    //! closed and opened again keeps its view)
    Gui::MDIView* ownView() const;
    //! whether \a widget is part of a view other than the page's own
    bool inOtherView(QWidget* widget) const;
    TechDrawHandler* toolHandler() const { return m_toolHandler.get(); }
    //! whether the page's dimensions take the mouse: not while a tool
    //! picks, so its clicks reach the edges under them
    void setDimensionsPickable(bool pickable);

    TechDraw::DrawPage* getDrawPage();

    void makeGrid(int width, int height, double step);
    void showGrid(bool state) { m_showGrid = state; }
    void updateViewport() { viewport()->repaint(); }

    bool isBalloonPlacing() const { return balloonPlacing; }
    void setBalloonPlacing(bool isPlacing) { balloonPlacing = isPlacing; }

    QLabel* getBalloonCursor() const { return balloonCursor; }
    void setBalloonCursor(QLabel* label) { balloonCursor = label; }

    void kbPanScroll(int xMove = 1, int yMove = 1);
    /// Thin bars laid over the page, or none, as General/HidePageScrollBars
    /// says (entries 221, 224)
    void updateScrollBars();
    QPointF getBalloonCursorPos() const { return balloonCursorPos; }
    void setBalloonCursorPos(QPoint pos) { balloonCursorPos = pos; }

    void activateCursor(QCursor cursor);
    /// The cursor the page goes back to: the arrow, or the cross while a
    /// panel waits for an element picked on it (setPickCursor)
    void resetCursor();
    /// A panel waits for an element picked on the page (Reattach, register
    /// 369): the cross, kept through pans, zooms and clicks
    void setPickCursor(bool on);
    bool hasPickCursor() const { return m_pickCursor; }
    void setPanCursor();
    void setZoomCursor();

    void pseudoContextEvent();

    void centerOnPage();

    TechDraw::DrawView* getBalloonParent() { return m_balloonParent; }

    /// The cosmetic point mode (TechDraw_CosmeticVertex, register 427): each
    /// left click adds a cosmetic vertex to the view under it, snapped to
    /// what the page highlights there (PageSnap); the view the pointer is in
    /// shows its dots and centre marks, as ever (aimAt()). It
    /// goes on until Esc, a right click, the command again, another command
    /// that changes the document, or the page hidden.
    void startPointMode();
    void endPointMode();
    bool isPointMode() const { return m_pointMode; }

    void zoomIn();
    void zoomOut();

    /// The page's pick bands (QGSPage::setPickScale) made for this view's
    /// zoom if it has changed since they were. Done before each mouse event
    /// the page takes, and once the zoom has settled: a zoom repaints the
    /// view, the paint sees the new zoom and starts a short timer, every
    /// further paint in a wheel's run of steps restarts it.
    void syncPickScale();

public Q_SLOTS:
    void setHighQualityAntialiasing(bool highQualityAntialiasing);

protected:
    void wheelEvent(QWheelEvent* event) override;
    void paintEvent(QPaintEvent* event) override;
#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    void enterEvent(QEvent* event) override;
#else
    void enterEvent(QEnterEvent* event) override;
#endif
    void leaveEvent(QEvent* event) override;
    void hideEvent(QHideEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseMoveEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void mouseDoubleClickEvent(QMouseEvent* event) override;
    bool event(QEvent* event) override;
    //! a press or the keyboard into another view, while a tool runs, ends it
    //! (register 577) -- not the keyboard Qt puts back as a window becomes the
    //! active one (722)
    bool eventFilter(QObject* watched, QEvent* event) override;
    void focusOutEvent(QFocusEvent* event) override;
    void keyPressEvent(QKeyEvent* event) override;
    void keyReleaseEvent(QKeyEvent* event) override;
    void contextMenuEvent(QContextMenuEvent* event) override;

    QColor getBackgroundColor();

    double getDevicePixelRatio() const;
    QPixmap prepareCursorPixmap(const char* iconName, QPoint& hotspot);

    void drawForeground(QPainter* painter, const QRectF& rect) override;
    void drawItems(QPainter* painter, int numItems, QGraphicsItem* items[],
                   const QStyleOptionGraphicsItem options[]) override;

    std::string getNavStyleParameter();
    Base::Type getStyleType(std::string model);

    void initNavigationStyle();
    void setNavigationStyle(std::string navParm);

    void createStandardCursors(double dpr);

private:
    /// Escape on the page in its edit, or under a panel working as one
    /// (register 465): says what ends it, or ends it keeping the changes
    /// with "Escape ends the edit" ticked. False with neither.
    bool escapeInEdit();

    RendererType m_renderer;
    QTimer* m_pickTimer = nullptr;

    bool drawBkg;
    QBrush* bkgBrush;
    QImage m_image;
    ViewProviderPage* m_vpPage;

    bool m_atCursor;
    int m_reversePan;
    int m_reverseScroll;

    QGSPage* m_scene;
    bool balloonPlacing;
    bool m_pickCursor = false;
    QLabel* balloonCursor;
    QPoint balloonCursorPos;
    QPoint balloonHotspot;
    TechDraw::DrawView* m_balloonParent;//temp field. used during balloon placing.

    QPoint panOrigin;

    bool m_showGrid;
    QPainterPath m_gridPath;

    QGVNavStyle* m_navStyle;

    class Private;
    std::unique_ptr<Private> d;

    QCursor panCursor;
    QCursor zoomCursor;

    MDIViewPage* m_parentMDI;
    QContextMenuEvent* m_saveContextEvent;

    std::unique_ptr<TechDrawHandler> m_toolHandler;
    //! a tool that ended, kept until the event that ended it is done
    std::unique_ptr<TechDrawHandler> m_retiredHandler;
    //! the context menu the right button a tool took brings is no menu
    bool m_swallowContextMenu = false;
    //! the running tool's menu while it is open (register 924)
    QPointer<QMenu> m_toolMenu;
    //! the buttons held as that menu closed -- a press beside it: their
    //! release is no click of the tool
    Qt::MouseButtons m_toolMenuClosedBy = Qt::NoButton;
    //! that press may still come to the page, as long as its button is held:
    //! Qt gives it on to what is under the menu
    bool m_toolMenuPressReplayed = false;
    //! A finger pressed on the page and held there opens the menu of what is
    //! under it, as the right button does (register 375): the press' place,
    //! the time it is held
    void armHold(QMouseEvent* press);
    void dropHold();
    void holdDone();
    //! A finger's press is a mouse's to the items, and selects what it is on
    //! at once: held back while the finger may still be held, given to them
    //! when it lifts (a tap) or moves (a drag), and never when it was held,
    //! so that what is selected stays so for the menu (register 969)
    void giveHeldPress();
    std::unique_ptr<QMouseEvent> m_heldPress;
    QTimer* m_holdTimer = nullptr;
    QPoint m_holdAt;
    //! the menu is open: the finger's own release is not the page's
    bool m_holdTaken = false;
    //! A page tool's gesture (register 603): the buttons it holds, where its
    //! first press was, whether it turned into navigation -- another button
    //! pressed, or a move past the drag distance with a button held -- and
    //! the left press its click picks with, kept for the release
    Qt::MouseButtons m_toolGestureButtons;
    QPoint m_toolGesturePress;
    bool m_toolGestureNavigates = false;
    std::unique_ptr<QMouseEvent> m_toolDeferredPress;

    // The page drawn by the backend (docs/TechDrawPortAndSection.md
    // sec 16 and 37): parameter-gated. The layer is the page's picture;
    // the Qt items of what it holds stay in the scene for the mouse and
    // are not painted (drawItems).
    // Damage-driven: each tracked view's signalGuiPaint (HLR done,
    // faces done, any repaint-worthy property change) marks only that
    // view dirty; a paint re-feeds exactly the dirty views. X/Y carry
    // no signal (the App side purges their touch), so the track caches
    // the fed position and a paint-time compare catches moves.
    // What a view shows of its state -- preselected, selected, a label
    // being dragged -- changes Qt items only: the scene reports where
    // (QGraphicsScene::changed), and the views that read from there
    // are fed their state again (m_vgState), which computes no
    // geometry.
    struct VgViewTrack
    {
        uint32_t layer = 0;
        float fedX = 0.0f;
        float fedY = 0.0f;
        // Visibility carries no signal either; -1 = not fed yet.
        int8_t fedVisible = -1;
        // The frame state its geometry was fed with (its dots and centre
        // marks follow it); -1 = not fed yet
        int8_t fedFrames = -1;
        fastsignals::scoped_connection repaint;
        // The view's Qt item, found again when it went away (a page
        // redrawn makes new ones), and where it stood in the scene when
        // it was last read: an item under a view that moves is carried
        // along with no X/Y of its own changing.
        QPointer<QGIView> qgiv;
        QPointF fedScenePos;
        // PageFeed::sceneExtent as of the last feed
        QRectF extent;
        // Its Qt item sits in a clip group, whatever the document says
        // of the view itself (a dimension of a view that is in one):
        // Qt's with the group, never fed.
        bool clipped = false;
    };
    void drawVgPreview(QPainter* painter);
    /// The scene changed there: mark the views that read from there.
    void vgSceneChanged(const QList<QRectF>& region);
    /// The scene's selection changed: mark the views whose selected items
    /// are not the ones they were. A change of an item's selection reaches
    /// changed() with no area (register 403).
    void vgSelectionChanged();
    /// Swap the viewport between the Qt raster one and a QOpenGLWidget
    /// (the composite's). Never from inside a paint.
    void setVgViewport(bool gl);
    /// The preview switched off in a running session: drop its state
    /// and give the page back to Qt as the constructor set it up.
    void leaveVgPreview();
    /// Lay the layer's picture of this paint over what is painted so
    /// far, once (see m_vgPending).
    void compositeVg(QPainter* painter);
    std::unique_ptr<Render::Page2D> m_vgPage;
    // The read-back's pixels, kept from paint to paint at the viewport's
    // size; given back, with the page's GPU targets, when the view is
    // hidden.
    std::vector<uint8_t> m_vgPixels;
    std::map<std::string, VgViewTrack> m_vgViews;
    std::set<std::string> m_vgDirty;
    // views to feed their state again, nothing else
    std::set<std::string> m_vgState;
    // The Qt items of the views the layer holds, as of this paint:
    // what drawItems leaves unpainted, with everything under them.
    // Compared, never dereferenced.
    std::unordered_set<const QGraphicsItem*> m_vgCovered;

    // The page painted with no IndirectPainting (register 761 b,
    // docs/TechDrawPortAndSection.md sec 40). With it, Qt listed every
    // item of the page, worked out a style option and a view rectangle
    // for each and handed them all to drawItems, which then skipped the
    // ones the layer holds: tens of thousands at a page's fit, a third of
    // the frame. Without it, Qt walks the scene from its top-level items
    // and asks an item's graphics effect to draw the item and everything
    // under it: a VgCoverEffect on each view the layer holds draws
    // nothing there, so Qt never visits what is under it, and one on the
    // template draws the template and lays the layer over it.
    // PageRendererVgVerify, and a covered view that has an effect of its
    // own already, keep IndirectPainting and drawItems.
    class VgCoverEffect;
    // The page whose viewport is being painted now, and that paint's
    // painter (drawBackground): an effect draws as the layer wants only
    // there -- a print, an export or another view of the scene paints the
    // items as they are. Compared, never dereferenced.
    static QGVPage* s_vgPainting;
    QPainter* m_vgPainter = nullptr;
    QTransform m_vgViewTransform;
    // A view the layer has not been fed (none yet, or a dimension added
    // since), under one it has: Qt does not reach it, the effect of the
    // outermost covered view above it paints it, by hand.
    std::unordered_map<const QGraphicsItem*, std::vector<QGraphicsItem*>> m_vgInside;
    // How many Qt items a covered view has, itself included, for
    // m_vgItemsCovered; counted once per feed of the page.
    std::unordered_map<const QGraphicsItem*, int> m_vgSubtreeSizes;
    int m_vgSubtreeSizesAt = -1;
    // a covered view or the template carries an effect not ours
    bool m_vgForeignEffect = false;
    bool vgPaintsIndirect() const;
    bool vgEnsureCoverEffect(QGraphicsItem* item, bool isTemplate);
    void vgRemoveCoverEffects();
    bool vgTemplateTakesLayer(const QRectF& exposed);
    int vgSubtreeSize(const QGraphicsItem* item);
    void vgPaintSubtree(QGraphicsItem* item, QPainter* painter);
    // The layer's picture of this paint: made in drawBackground, laid
    // over the template in drawItems -- the template is Qt's, painted
    // first there -- or in drawForeground when there was no item to
    // paint (docs/TechDrawPortAndSection.md sec 39). A GL texture (the
    // compositor) or m_vgPixels (the read-back).
    enum class VgPending
    {
        None,
        Texture,
        Pixels
    };
    VgPending m_vgPending = VgPending::None;
    uintptr_t m_vgTexture = 0;
    int m_vgPendingW = 0;
    int m_vgPendingH = 0;
    qreal m_vgPendingDpr = 1.0;
    // The layer reached the page in the paint under way. Until it
    // does, the Qt items are the page and all of them are painted.
    bool m_vgDrawn = false;
    // look for the Qt items of the views that have none (drawVgPreview)
    bool m_vgResolve = true;
    QMetaObject::Connection m_vgSceneConnection;
    QMetaObject::Connection m_vgSelectionConnection;
    // Each view's selected Qt items as of the last change of selection,
    // by the view's name. Compared, never dereferenced.
    std::map<std::string, std::set<const QGraphicsItem*>> m_vgSelected;
    // Counted afresh by every paint. Covered: the Qt items the layer
    // holds that were not painted -- with the cover effects (below), every
    // item under a view whose painting was skipped. Painted: the Qt items
    // the page painted itself -- with IndirectPainting, every one it handed
    // to Qt or painted by hand in drawItems; with the cover effects, only
    // what it painted by hand under a covered view (Qt's own painting of
    // the rest is not seen).
    int m_vgItemsCovered = 0;
    int m_vgItemsPainted = 0;
    int m_vgItemsListed = 0;
    // painted directly: the items under the views the cover effects
    // held back from Qt's walk, the views themselves not counted
    int m_vgItemsHeldBack = 0;
    bool m_vgListedByWalk = false;
    int m_vgViewFeeds = 0;
    int m_vgGeometryFeeds = 0;
    int m_vgSelectionMarks = 0;
    // vgFrameStatesChanged() since the last paint: compare the views'
    // frame states with the ones they were fed with
    bool m_vgFramesChanged = false;
    size_t m_vgPageStructure = 0;
    // The GL compositor's state: the blitter lives in the viewport's
    // context, warmup is attempted once, the active log line printed
    // once.
    QOpenGLTextureBlitter* m_vgBlitter = nullptr;
    bool m_vgWarmupTried = false;
    bool m_vgCompositeLogged = false;

    // the cosmetic point mode (startPointMode())
    bool m_pointMode = false;
    // the right click that ended it: its context menu is not shown
    bool m_pointModeEndedByRightClick = false;
    // a right or middle press in the point mode: a click ends the mode, a
    // drag past the drag distance pans and keeps it (register 464)
    Qt::MouseButton m_pointModeEndButton = Qt::NoButton;
    QPoint m_pointModeEndPress;
    bool m_pointModeEndDragged = false;

    // The page's pick order (PagePick, register 442): a move's hover and a
    // press go to the item the order picks under the pointer.
    void steeredMove(QMouseEvent* event);
    void steeredPress(QMouseEvent* event, bool doubleClick);
    /// what Qt hovered at the last move -- the leaf and its ancestors that
    /// take hover -- compared by address only, never followed: an item
    /// switched off for a move is left by us, as Qt would drop it unleft
    std::vector<QGraphicsItem*> m_hoverChain;
    // the command callback that ends it when another command runs
    int m_pointModeCallback = -1;
    /// With the page's frames hidden, the view whose region the pointer at
    /// \a viewportPos is in shows its dots (QGIView::setAimed, register
    /// 469); the innermost where regions overlap. Kept while a drag has
    /// the mouse, a section line's say: the view it began in.
    void aimAt(const QPoint& viewportPos);
    /// \a view aimed at, null none: the dots of it and of the view aimed
    /// at before shown and hidden at once
    void aim(TechDraw::DrawView* view);
    void pointModeAdd(QMouseEvent* event);
    void pointModeHints();
    // ends the mode; from a command callback the callback is unregistered
    // a turn later (CommandManager is walking its callbacks then)
    void finishPointMode(bool fromCallback);
};

}// namespace TechDrawGui

#endif// TECHDRAWGUI_QGVIEW_H
