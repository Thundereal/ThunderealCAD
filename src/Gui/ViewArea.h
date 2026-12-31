/***************************************************************************
 *   Copyright (c) 2026 realthunder <realthunder.dev@gmail.com>            *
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

#ifndef GUI_VIEWAREA_H
#define GUI_VIEWAREA_H

#include <functional>
#include <string>
#include <vector>
#include <QPointer>
#include <QSplitter>
#include "MDIView.h"

class QLabel;

namespace Gui {

class ViewArea;
class ViewAreaCanvas;
class ViewAreaCell;
class ViewAreaZone;
class ViewAreaMenuButton;
class ViewAreaHighlight;
namespace TaskView {
class TaskPanelHost;
}

/** The splitter used inside a ViewArea.
 *
 * Adds public splitter dragging (to put the border of a corner-drag
 * split where it was released), handles that show a drag as frames and
 * move on release, and a context menu on them. Its border is thinner
 * than a splitter's elsewhere in the program.
 */
class GuiExport ViewAreaSplitter : public QSplitter
{
    Q_OBJECT

public:
    ViewAreaSplitter(Qt::Orientation orientation, QWidget *parent = nullptr);

    static constexpr int HandleWidth = 3;

    void dragSplitter(int pos, int index) { moveSplitter(pos, index); }

    /// What applyLayout's parser asked setSizes for. A never-shown
    /// splitter neither answers sizes() with those values nor honors
    /// them at realization (the missing space is handed out EQUALLY,
    /// skewing every ratio toward even) -- so the root-adoption step
    /// reads THIS, and resizeEvent re-applies it, scaled, at the first
    /// real geometry.
    QList<int> initialSizes;

    /// This splitter is a PANEL PAIR (docs/TaskPanelPerView.md sec 15.4):
    /// it stands in the slot of one cell, and holds that cell and the
    /// panel cell beside it. Everything that takes a cell's parent
    /// splitter for the cell's place in the tree looks through it
    /// (ViewArea::splitCell, joinTargetFor, toggleMaximizeCell,
    /// collapseCell).
    bool panelPair = false;
    /// For a pair: the sizes of the splitter it stands in from before it
    /// was put there, and as they were left once it stood. A pair that
    /// does not fit its slot -- a view asks for 400 pixels, a panel for
    /// more beside it -- takes room from its neighbours; with these they
    /// get it back when the panel goes, unless somebody has moved the
    /// borders in between.
    QList<int> slotBefore;
    QList<int> slotAfter;

protected:
    void resizeEvent(QResizeEvent *) override;

protected:
    QSplitterHandle *createHandle() override;
};

/** One tile of a ViewArea.
 *
 * A cell is a thin frame hosting exactly one embedded MDIView (its
 * "child view") -- a View3DInventor, later a TechDraw page or any other
 * MDIView type. The cell owns the widget Qt-wise; document attachment
 * stays with the child view itself, so per-view persistence, message
 * handling and selection keep working unchanged (see docs/SplitViews.md
 * sec 5.2).
 */
class GuiExport ViewAreaCell : public QWidget
{
    Q_OBJECT

public:
    explicit ViewAreaCell(ViewArea *area);
    ~ViewAreaCell() override;

    ViewArea *area() const { return _area; }
    MDIView *childView() const { return _child; }

    /// Reparent \a view into this cell. The cell must be empty.
    void hostView(MDIView *view);
    /// Detach the child view from the cell without deleting it.
    MDIView *releaseView();
    /// The per-cell menu (docs/SplitViews.md sec 5.4/5.5): cell
    /// management plus the content selector. Opened by the corner
    /// button; \a globalPos anchors it.
    void showCellMenu(const QPoint &globalPos);
    /// Reveal (or hide again) the two corner action zones without the
    /// cursor being on them. Hovering the menu button asks for this:
    /// the button is the discoverable chrome, so it is where the
    /// invisible zones get pointed out (docs/SplitViews.md sec 5.4).
    void showZoneHint(bool on);
    /// Repaint the active-cell border. It lives on a raised child
    /// widget, so update() on the cell does not reach it.
    void updateHighlight();
    /// The task panel laid over this cell, or null: the page of the
    /// dialog the child view owns, while task panels are shown in their
    /// views (docs/TaskPanelPerView.md sec 5.2). The host is the task
    /// view's, stands clear of the cell's own chrome, and follows the
    /// view when it leaves the cell.
    TaskView::TaskPanelHost *taskHost() const;

    /** The least a split or a border drag leaves a cell: the minimum cell
     * size (View/OpenView/MinimumCellSize), and never more than 400 x 300,
     * so that a large setting refuses splits without pushing the main
     * window off the screen. Not the least a shrinking window leaves it: a
     * maximized area asks no least size of the MDI area (MDIView::
     * minimumSizeHint, register 492), and where the window is smaller than
     * the split needs the cells share what there is, under this.
     */
    QSize minimumSizeHint() const override;

    /** Put the menu button and the two corner zones in their places:
     * the corners, except that a zone steps aside from a scroll bar of
     * the hosted view it would lie on. A bar laid over the view
     * (OverlayScrollBars) gives way instead: it stops short of them.
     */
    void placeChrome();

protected:
    void paintEvent(QPaintEvent *) override;
    void childEvent(QChildEvent *) override;
    void resizeEvent(QResizeEvent *) override;
    void enterEvent(QEnterEvent *) override;
    /// Watches the hosted view's scroll bars come and go (placeChrome).
    bool eventFilter(QObject *, QEvent *) override;

private:
    ViewArea *_area;
    QPointer<MDIView> _child;
    ViewAreaZone *_zoneTopRight;
    ViewAreaZone *_zoneBottomLeft;
    ViewAreaMenuButton *_menuButton;
    ViewAreaHighlight *_highlight;
    /// Activation order stamp (ViewArea::_mruCounter at last
    /// activation); the placement policy's reuse step picks the
    /// highest among matching cells.
    int _mruStamp = 0;

    friend class ViewArea;
};

/** The cell a task panel stands in beside its view
 * (docs/TaskPanelPerView.md sec 15.4).
 *
 * Not a ViewAreaCell, and that is the point of it: whatever counts, walks
 * or picks the cells of a view area -- the last one closing the
 * container, the active cell, the join gesture, the placement of a new
 * view, the layout saved with the document -- does not see it. It stands
 * with its cell in a splitter of their own, the pair, which takes the
 * slot the cell had; so the tree around them keeps its shape and its
 * sizes, and taking the panel cell away is putting the cell back.
 *
 * It is made and removed by ViewArea::panelCell / removePanelCell, on
 * behalf of the task panel's host, which is its one child.
 */
class GuiExport ViewAreaPanelCell : public QWidget
{
    Q_OBJECT

public:
    explicit ViewAreaPanelCell(ViewAreaCell *cell);

    /// The cell this one stands beside
    ViewAreaCell *cell() const { return _cell; }

    /// The least a panel cell is given across
    static constexpr int MinExtent = 120;

private:
    QPointer<ViewAreaCell> _cell;
};

/** A Blender-style corner action zone.
 *
 * Every cell carries one in its top right and bottom left corner.
 * Dragging from it INTO the cell splits it along the dominant drag
 * axis, the new view on the corner's side of the border (top right:
 * right or top; bottom left: left or bottom), and keeps adjusting the
 * new border until release; dragging
 * ACROSS the cell border into an adjacent sibling cell arms a join --
 * the doomed neighbor gets a stop sign, releasing the left button
 * commits; dragging back, Escape or any other mouse button cancels
 * (docs/SplitViews.md sec 5.4).
 */
class GuiExport ViewAreaZone : public QWidget
{
    Q_OBJECT

public:
    enum Corner { TopRight, BottomLeft };
    ViewAreaZone(ViewAreaCell *cell, Corner corner);

    static constexpr int Size = 14;

    /// Paint the grip although the cursor is elsewhere, dimmer than a
    /// real hover. Driven by the cell's menu button (showZoneHint).
    void setHint(bool on);
    /// Give a drag under way up: nothing is split or joined.
    void cancelDrag();

protected:
    bool event(QEvent *) override;
    void mousePressEvent(QMouseEvent *) override;
    void mouseMoveEvent(QMouseEvent *) override;
    void mouseReleaseEvent(QMouseEvent *) override;
    void contextMenuEvent(QContextMenuEvent *) override;
    void paintEvent(QPaintEvent *) override;
    void enterEvent(QEnterEvent *) override;
    void leaveEvent(QEvent *) override;
    /// On the application while a drag is under way: Escape cancels it.
    bool eventFilter(QObject *, QEvent *) override;

private:
    void armJoin(ViewAreaCell *target, Qt::Orientation axis, bool after);
    void disarmJoin();
    void armJoinSlot(QWidget *slot, Qt::Orientation axis, bool after);
    void armSplit(const QPoint &global, const QPoint &delta);
    void disarmSplit();
    bool armOutSplit(ViewAreaCell *target, Qt::Orientation axis, bool after,
                     const QPoint &global);
    void disarmOutSplit();
    void endDrag();
    /// the cursor and the status bar's hint for what letting go does now
    void showAction();

    ViewAreaCell *_cell;
    Corner _corner;
    bool _hover = false;
    bool _hint = false;
    bool _dragging = false;
    QPoint _pressGlobal;
    // armed split: nothing is split until the release; the frames show
    // the two cells the one will become, the border under the cursor
    bool _splitArmed = false;
    bool _splitRefused = false;
    // dragged past the minimum: the drag closes the cell (register 419)
    bool _closeArmed = false;
    Qt::Orientation _splitOrientation = Qt::Horizontal;
    // the new cell before the one split (left or above): the side of the
    // corner the drag started from (docs/SplitViews.md sec 5.4)
    bool _splitNewFirst = false;
    int _splitAt = 0;  // the border, from the cell's leading edge
    // armed join
    QPointer<ViewAreaCell> _joinTarget;
    Qt::Orientation _joinAxis = Qt::Horizontal;
    bool _joinAfter = false;
    // a whole row or column the release closes: a neighbour's (the join)
    // or this view's own, dragged across it (register 439)
    QPointer<QWidget> _joinSlot;
    QPointer<QWidget> _closeSlot;
    Qt::Orientation _closeAxis = Qt::Horizontal;
    // an outward drag splitting the neighbour it is in (register 429)
    QPointer<ViewAreaCell> _outTarget;
    bool _outRefused = false;
    // the status bar's hint area while dragging: what it said before, put
    // back at the end, and the key of the hint shown (register 433)
    QPointer<QLabel> _hintLabel;
    QString _hintsBefore;
    QString _hintShown;
};

/** A Blender-style tiled container of embedded views.
 *
 * One ViewArea occupies one MDI tab and hosts a binary splitter tree
 * whose leaves are ViewAreaCell tiles, each embedding a whole child
 * MDIView. The container owns layout and split/join only; activation is
 * forwarded so that MainWindow::activeWindow() always resolves to the
 * focused child view, keeping the existing command layer working on the
 * focused tile. Design: docs/SplitViews.md.
 */
class GuiExport ViewArea : public MDIView
{
    Q_OBJECT

    PROPERTY_HEADER_WITH_OVERRIDE(Gui::ViewArea);

public:
    ViewArea(Gui::Document* pcDocument, QWidget* parent,
             Qt::WindowFlags wflags=Qt::WindowFlags());
    ~ViewArea() override;

    const char *getName() const override;

    /// The enclosing ViewArea of a widget, or null if not embedded in one.
    static ViewArea *areaOf(const QWidget *w);
    /** Replace an MDI-hosted view's sub window with a new ViewArea
     * containing the view as its first cell. Returns null if \a view is
     * not currently hosted in the MDI area.
     */
    static ViewArea *wrap(MDIView *view);

    /** While one is held, the keyboard moved into another cell does not
     * make that cell the active one; when the last goes, the focus there
     * was when the first was taken is given back, if it moved and is still
     * to be had. For moves nobody asked for: a style sheet applied has Qt
     * show every maximized sub window normal and maximized again, which
     * hands the keyboard along the tab chain into the next cell and back,
     * and the cell it was left in became the active view -- on Windows the
     * 3D view beside a drawing page, whose task panel then went out of
     * sight (register 661).
     */
    class GuiExport FocusHold
    {
    public:
        FocusHold();
        ~FocusHold();
        FocusHold(const FocusHold&) = delete;
        FocusHold& operator=(const FocusHold&) = delete;

    private:
        QPointer<QWidget> _focus;
    };

    ViewAreaCell *activeCell() const { return _activeCell; }
    /** Hint the corner zones (ViewAreaCell::showZoneHint) of the cells
     * \a handle borders, clearing every other cell's hint; \a on false
     * clears them all. A hovered splitter handle asks for this, so a
     * border points at the gesture that makes and removes it
     * (docs/SplitViews.md sec 18).
     */
    void showZoneHintAt(const QSplitterHandle *handle, bool on);
    ViewAreaCell *cellOf(const MDIView *view) const;
    std::vector<ViewAreaCell*> cells() const;
    int cellCount() const;

    /** Split \a cell along \a orientation (Qt::Horizontal = side by
     * side). The new cell hosts \a newChild if given, else a clone of
     * the cell's current child view (camera copied). The new cell goes
     * after \a cell (right of it or below), or before it (left or above)
     * with \a newFirst. \a share, when not negative, is where the
     * border between the two goes, in pixels from the leading (left or
     * top) edge of \a cell; the default halves it. Returns the new cell,
     * or null if the content cannot be cloned or a cell would go under
     * the minimum cell size (canSplitCell; said in the report view).
     */
    ViewAreaCell *splitCell(ViewAreaCell *cell, Qt::Orientation orientation,
                            MDIView *newChild = nullptr, int share = -1,
                            bool newFirst = false);
    /** The panel cell beside \a cell, on \a side of it
     * (docs/TaskPanelPerView.md sec 15.4).
     *
     * Made when there is none: the cell's slot in its splitter is taken
     * by a pair holding the two. With one there already, it is moved to
     * \a side. \a extent is its size across, in pixels; 0 leaves an
     * existing one as it is and gives a new one a third of the slot.
     * Null when \a cell is not one of this container's.
     */
    ViewAreaPanelCell *panelCell(ViewAreaCell *cell, Qt::Edge side, int extent = 0);
    /// The panel cell beside \a cell, or null
    ViewAreaPanelCell *panelCellOf(const ViewAreaCell *cell) const;
    /// Take the panel cell beside \a cell away, with whatever is in it:
    /// the cell has its slot back. Nothing when it has none.
    void removePanelCell(ViewAreaCell *cell);

    /** Close \a cell: its child view goes through its normal close path
     * (which may refuse), the tile collapses into its neighbors. When
     * the last cell closes the whole container closes.
     */
    bool closeCell(ViewAreaCell *cell);
    /** Close \a cell as above, its room going to one neighbour only: the
     * one after it along \a axis when \a heirAfter, else the one before;
     * the other side when there is none that way. Where its row has no
     * such neighbour, or only one, the room goes as closeCell() gives it.
     * A corner drag's close (register 434).
     */
    bool closeCell(ViewAreaCell *cell, Qt::Orientation axis, bool heirAfter);
    /** The cells inside \a slot: the cell it stands for, or every cell of
     * a row or column (a splitter of the tree).
     */
    std::vector<ViewAreaCell*> cellsIn(QWidget *slot) const;
    /** Close every cell of \a slot -- a cell, or a whole row or column --
     * its room going to the one neighbour closeCell(cell, axis, heirAfter)
     * would give it to. A view that refuses to close stays, with the room
     * the others leave it; the rest close. Never the last row or column
     * of the area. Register 439.
     */
    bool closeSlot(QWidget *slot, Qt::Orientation axis, bool heirAfter);
    /** What stands beside \a cell along \a axis in its row: a cell or a
     * whole row or column; null when its row runs the other way.
     */
    QWidget *neighbourSlotFor(ViewAreaCell *cell, Qt::Orientation axis, bool after) const;
    /** The row or column \a cell is in, across \a axis: the splitter
     * holding it, when that runs the other way and is not the whole area.
     */
    QWidget *crossSlotFor(ViewAreaCell *cell, Qt::Orientation axis) const;
    /** The view across \a cell's border on the \a after side along \a axis,
     * at \a global's place along that border: one of the views that touch
     * the border, never one behind them. Null when nothing stands there.
     * Register 443.
     */
    ViewAreaCell *borderCellFor(ViewAreaCell *cell, Qt::Orientation axis, bool after,
                                const QPoint &global) const;
    /** Take \a view away without asking it: what it shows was deleted
     * or hidden, so there is no close to refuse. The view leaves its
     * cell now and is deleted when control is back in the event loop
     * (the caller may be inside one of the view's own handlers); the
     * cell collapses now -- except the last one, which stays, empty:
     * closing the container would close its document. What
     * MainWindow::removeWindow does for a view that sits in a cell.
     * False if \a view is not hosted here.
     */
    bool removeView(MDIView *view);

    /** One frame of a drag's preview: the place a cell will have once
     * the drag is released, in this container's coordinates.
     */
    struct DragFrame {
        enum Kind {
            Kept,     ///< a cell that stays, at the size it will have
            Fresh,    ///< the cell a split makes
            Going,    ///< the neighbor a join closes
            Refused,  ///< a split that would leave a cell too small
        };
        QRect rect;
        Kind kind = Kept;
        /// For Going: the way the join swallows it
        Qt::Orientation axis = Qt::Horizontal;
        bool after = true;
    };
    /** Show what a drag under way will do when it is released, as
     * translucent frames over the cells it changes -- the way an overlay
     * dock widget shows its drag. \a operation names it ("split",
     * "join", "resize"); the layout itself is not touched until the
     * release, so a 3D view is not resized at every mouse move. An
     * empty list hides the frames (docs/SplitViews.md sec 5.4).
     */
    void showDragFrames(const char *operation, const QList<DragFrame> &frames);
    void hideDragFrames() { showDragFrames("", {}); }
    /** The frames of a border drag: the handle before widget \a index of
     * \a splitter moved to \a pos. EVERY cell whose geometry the move
     * changes gets one -- the cells of a nested splitter on either
     * side, and the ones a neighbor at its minimum pushes on.
     */
    QList<DragFrame> resizeFrames(const QSplitter *splitter, int index, int pos) const;
    /** The frames of a split of \a cell along \a orientation with the
     * new border at \a global (clamped so that neither half goes under
     * the minimum cell size); one Refused frame when the cell cannot be
     * split. \a at receives the clamped border position, measured from
     * the cell's leading edge along \a orientation. The fresh frame is
     * after the kept one, or before it with \a newFirst (splitCell).
     */
    QList<DragFrame> splitFrames(ViewAreaCell *cell, Qt::Orientation orientation,
                                 const QPoint &global, int *at = nullptr,
                                 bool newFirst = false) const;
    /** Whether \a cell can be split along \a orientation without a cell
     * -- either half, the new one included -- going under the minimum
     * cell size (View/OpenView/MinimumCellSize). With \a report, a
     * refusal is said in the report view, not more than once in a while.
     * A cell that has no geometry yet (a layout being restored) can
     * always be split.
     */
    bool canSplitCell(const ViewAreaCell *cell, Qt::Orientation orientation,
                      bool report = false) const;
    /** Say that \a cell is too small to split for the minimum cell size:
     * in the status bar and, with \a inReport, as a warning in the report
     * view, each time it is refused, by any route (register 413). A corner
     * drag says it in the status bar only, as the cursor turns (419).
     */
    void reportRefusedSplit(const ViewAreaCell *cell, bool inReport = true) const;

    /** Replace \a cell's content with \a view -- the Blender "switch
     * the area's editor" operation. The old child goes through its
     * normal close path (which may refuse); \a view may currently be
     * hosted in the MDI area (its tab is taken over) or be parentless.
     * Returns false if the old child refused to close or \a view is
     * embedded elsewhere.
     */
    bool setCellView(ViewAreaCell *cell, MDIView *view);

    /** The most-recently-active cell whose child view satisfies
     * \a pred, or null -- the placement policy's reuse candidate
     * (docs/ViewPlacement.md sec 3.2). Cells never activated rank
     * lowest, in tree order.
     */
    ViewAreaCell *lastUsedCell(
            const std::function<bool(MDIView*)> &pred) const;

    /** Make the cell hosting \a view the active tile and activate its
     * window; false if \a view is not hosted here. The placement
     * policy's activation step -- splitCell deliberately keeps the
     * ORIGINAL cell active for gesture splits.
     */
    bool activateCellOf(MDIView *view);
    /** \a view was made the main window's active view: its cell becomes
     * the active tile, and takes the keyboard when another cell had it.
     * The other half of activateCellOf, for the main window itself, which
     * is activating the window already -- so that the two never disagree
     * about which view is the one worked in (docs/SplitViews.md sec 21).
     * Nothing when \a view is not hosted here.
     */
    void noteActiveView(MDIView *view);

    /** The adjacent sibling cell a join from \a cell along \a axis can
     * consume (Blender's aligned-edge rule: same parent splitter, leaf
     * only). \a after selects the right/bottom neighbor. Null when the
     * join is not legal.
     */
    ViewAreaCell *joinTargetFor(ViewAreaCell *cell, Qt::Orientation axis,
                                bool after) const;

    /** Blender's maximize-area: temporarily give \a cell the whole
     * container; calling again (or with the maximized cell) restores
     * the layout. Split/close/replace operations restore first.
     */
    void toggleMaximizeCell(ViewAreaCell *cell);
    ViewAreaCell *maximizedCell() const { return _maximizedCell; }
    /** Maximize \a cell once the container has its first real
     * geometry. Restoring a saved maximize cannot toggle right away:
     * toggleMaximizeCell records the pre-maximize splitter state to
     * put back later, and recording before layout captures degenerate
     * sizes -- un-maximizing then lost the saved proportions.
     */
    void setPendingMaximize(ViewAreaCell *cell);
    /// The pre-maximize sizes of \a sp while a cell is maximized;
    /// empty when not maximized or \a sp is not recorded. What lets
    /// layoutString persist the underlying proportions rather than the
    /// degenerate hidden-sibling ones.
    QList<int> preMaximizeSizes(const QSplitter *sp) const;

    /** Serialize the splitter tree for GuiDocument.xml: leaves through
     * \a leafToken (empty result drops the leaf), groups as
     * orientation + permille sizes. Example: "H{330,670|L0,V{500,500|L1,O:Page}}".
     */
    std::string layoutString(
            const std::function<std::string(MDIView*)> &leafToken) const;
    /** Rebuild the tree of a FRESH container (single empty cell) from a
     * layoutString. Leaves resolve through \a tokenToView (null skips
     * the leaf); single-child groups flatten. Returns false when
     * nothing could be resolved (the container is left with one empty
     * cell).
     */
    bool applyLayout(const std::string &layout,
            const std::function<MDIView*(const std::string&)> &tokenToView);
    /** Detach \a view from wherever it is hosted -- a cell (the cell
     * stays, empty), an MDI tab (taken over), or nowhere -- so it can
     * be hosted in a cell.
     */
    static void detachViewForHosting(MDIView *view);

    /** Bring the unified canvas (docs/SplitViews.md sec 13) in line with
     * the current layout, or tear it down when it is not wanted. One
     * canvas draws every 3D cell as a sub-view of a single backend
     * instead of composing each cell's own GL widget; the pref is
     * View/UnifiedCanvas, default off. Idempotent -- called after every
     * layout, activation and size change.
     */
    void syncCanvas();
    /// The unified canvas, or null when the container composes widgets.
    ViewAreaCanvas *canvas() const { return _canvas; }
    /// Make \a cell the active tile. Public for the canvas: its cells'
    /// child views are hidden, so activation can no longer ride the
    /// child's focus event.
    void setCanvasActiveCell(ViewAreaCell *cell);

    /// The focused child view; what activation resolves to.
    MDIView *activeSubView() override;

    bool onMsg(const char* pMsg, const char** ppReturn) override;
    bool onHasMsg(const char* pMsg) const override;
    bool canClose() override;
    void deleteSelf() override;
    void viewAll() override;
    void onUpdate() override;
    bool containsViewProvider(const ViewProvider*) const override;
    void print() override;
    void printPdf() override;
    void exportPdf(const QString& filename) override;
    void printToPdf(const QString& filename, bool landscape) override;
    void printPreview() override;
    void print(QPrinter*) override;
    QStringList undoActions() const override;
    QStringList redoActions() const override;
    void setOverrideCursor(const QCursor&) override;
    void restoreOverrideCursor() override;

protected:
    void closeEvent(QCloseEvent *) override;
    void resizeEvent(QResizeEvent *) override;
    void setActiveCell(ViewAreaCell *cell, bool activateWindow = true);
    void onFocusChanged(QWidget *old, QWidget *now);
    /// Qt-level destruction of a hosted child view (e.g. document close).
    void childViewGone(ViewAreaCell *cell);
    MDIView *cloneChildFor(ViewAreaCell *cell);
    void collapseCell(ViewAreaCell *cell);

private:
    /// Take an MDI-hosted view out of its QMdiSubWindow, keeping it alive.
    static void stealFromMdiArea(MDIView *view);
    /// Fire a queued setPendingMaximize once geometry is real.
    void armPendingMaximize();

    /// What toggleMaximizeCell must put back: the splitter's full
    /// state, plus its plain sizes so layoutString can persist the
    /// UNDERLYING proportions while a cell is maximized (saveState is
    /// an opaque blob; sizes are readable).
    struct MaximizeState {
        QPointer<QSplitter> splitter;
        QByteArray state;
        QList<int> sizes;
    };

    ViewAreaSplitter *_rootSplitter;
    ViewAreaCanvas *_canvas = nullptr;
    QPointer<ViewAreaCell> _activeCell;
    QPointer<ViewAreaCell> _maximizedCell;
    QPointer<ViewAreaCell> _pendingMaximize;
    std::vector<MaximizeState> _maximizeRestore;
    QPointer<QWidget> _dragFrames;
    bool _closing = false;
    int _mruCounter = 0;
    /// The FocusHold objects there are
    static int _focusHolds;

    friend class ViewAreaCell;
    friend class ViewAreaZone;
};

} // namespace Gui

#endif // GUI_VIEWAREA_H
