/***************************************************************************
 *   Copyright (c) 2026 FreeCAD Project Association                        *
 *                                                                         *
 *   This file is part of FreeCAD.                                         *
 *                                                                         *
 *   FreeCAD is free software: you can redistribute it and/or modify it    *
 *   under the terms of the GNU Lesser General Public License as           *
 *   published by the Free Software Foundation, either version 2.1 of the  *
 *   License, or (at your option) any later version.                       *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful, but        *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
 *   Lesser General Public License for more details.                       *
 *                                                                         *
 *   You should have received a copy of the GNU Lesser General Public      *
 *   License along with FreeCAD. If not, see                               *
 *   <https://www.gnu.org/licenses/>.                                      *
 **************************************************************************/

#ifndef GUI_FW_PANELMIRROR_H
#define GUI_FW_PANELMIRROR_H

/* The panel mirror (docs/Sandbox.md 7.19): the desktop's task panel --
 * the real widget tree `Control().showDialog` put up, whatever
 * workbench built it, C++ or Python, unmodified -- as models in the
 * store, for a subscriber that renders them somewhere else (the
 * browser's DOM tier, docs/ThinClient.md 8.11).  The workbench's slots,
 * event filters, timers and Coin trackers keep running on the host,
 * where the real widget is; the client sees a reflection and writes
 * back through the store into the real widget, whose own signals run
 * the panel's slots.
 *
 * Ids: `panel` is the list object whose layout is the dialogs up, in
 * order (one until nested modals join it); `panel:<n>` a dialog root (a
 * `QDialog` model whose `qtClass` is the TaskDialog's class name), n
 * minted per process and never reused; `pw:<n>` every mirrored widget,
 * likewise.  A root's layout is its `TaskBox`es (each a `QGroupBox`
 * model with `qtClass` "Gui::TaskView::TaskBox") and the task view's
 * button box (a `QDialogButtonBox` model whose buttons are `QPushButton`
 * models carrying `standardButton`); a box's layout is the walk of its
 * content: the real layout tree as `Layout`s of the same kind, the
 * widgets as the model their class chain lands on through
 * `Fw::createWidget`, bound to the real widget by `FwQt::View::bind`.
 *
 * The bag is kept current from the widget's own evidence: an event
 * filter marks a widget dirty on Paint, Show, Hide and the change
 * events, and a 0 ms flush re-reads the dirty widgets' keys through the
 * meta-object and writes only what differs.  Structure -- children
 * added or removed, a layout request -- schedules a re-walk on a 0 ms
 * tick, diffed against the real -> model map: new widgets opened, gone
 * ones released, a changed container re-sent as one layout update.
 *
 * Opens go out in reference order with the root last, so a subscriber
 * mounts once; the root's close implies the subtree (the children are
 * released without a message).  Runs only while something asked
 * (`start`), stops with the last subscriber (`stop`).
 *
 * M2: an item view's rows are REFLECTED (`FwQt::View::reflectItems`):
 * the real model's rows go out in the open's `items` and change as
 * item ops, a client's item op lands in the real model.  A leaf the
 * class table does not know and that has nothing inside (a custom-
 * painted widget) is a PICTURE: a `QLabel` model with the real class as
 * `qtClass` and a `pixmap` key holding an `img:` id from `ImageStore`,
 * re-grabbed on the widget's repaint (rate-capped per widget, the
 * device pixel ratio ignored, the longest side capped), a new id sent
 * only when the bytes changed, so many pictures per panel at most.
 * Button icons and label pixmaps travel the same way.
 *
 * M5 (docs/TaskPanelPerView.md sec 6): every task dialog open is a root,
 * not the one the desktop's task view shows -- each view may have one,
 * a served client's included -- and each root, a top-level dialog's too,
 * has an owner: the dialog's view, or the view being handled when the
 * window showed. `ownerOf` answers it for any of the mirror's ids, which
 * is what the widget stream sends a client by.
 *
 * M3: a top-level `QDialog` shown while the mirror runs -- a panel
 * slot's `QMessageBox`, a non-native `QFileDialog`, a workbench's own
 * dialog, modal or not -- is a further root `dialog:<n>` in the `panel`
 * list, walked the same way from the real window (a message box's
 * text and buttons are ordinary widgets), found by an application-wide
 * event filter on the window's Show and closed on its Hide; the nested
 * `exec()` loop keeps serving the socket and the tick.  A picture leaf
 * takes mouse input back: a `mouse` request is replayed as a
 * `QMouseEvent` at the picture's coordinates (scaled back when the grab
 * was), `wheel` as a `QWheelEvent`.
 */

#include <QDialogButtonBox>
#include <QElapsedTimer>
#include <QHash>
#include <QList>
#include <QObject>
#include <QPointer>
#include <QSet>
#include <QStringList>
#include <QTimer>
#include <QVariantMap>

#include <functional>

#include <fastsignals/signal.h>

#include <FCGlobal.h>
#include <Gui/TaskOwner.h>

class QLayout;
class QWidget;

namespace Gui
{
namespace Fw
{

class Layout;
class Widget;

class GuiExport PanelMirror : public QObject
{
    Q_OBJECT
public:
    static PanelMirror& instance();

    /// Follow the task panel (idempotent): the dialog up now is mirrored
    /// at once, later ones as `Control` shows them.
    void start();
    /// Take every mirrored object out of the store.
    void stop();
    bool isRunning() const
    {
        return _running;
    }
    /// Whether a store id is one of the mirror's.
    static bool owns(const QString& id);
    static QString listId()
    {
        return QStringLiteral("panel");
    }
    /// The id of the newest task panel's root up now, or empty.
    QString panelId() const;
    /// The ids of the task panels' roots up now, in show order (M5).
    QStringList panelIds() const;
    /// Whose a mirrored id is (M5): the owner of the root it is under --
    /// a task dialog's view, or for a top-level dialog the view being
    /// handled when it showed. Nobody for the list, an id not the
    /// mirror's, and a dialog shown with no view to name.
    TaskOwner ownerOf(const QString& id) const;
    /// The ids of the top-level dialogs mirrored now (M3), in show order.
    QStringList dialogIds() const;
    int dialogCount() const
    {
        return _roots.size();
    }

    /// Mirror a top-level dialog window now (what the application filter
    /// does on the tick after its Show; a test calls it directly).
    void showDialog(QWidget* window);
    /// Close a dialog root (the root's close message, the subtree silent).
    void hideDialog(QWidget* window);

    /// Mirror a dialog's content now: `dialogClass` the TaskDialog's
    /// class name, `contents` its boxes (what `getDialogContent` gives),
    /// `buttons` the task view's button box or nullptr, `owner` the
    /// dialog's.  What the `Control` hook does on its tick; a test calls
    /// it directly.  A dialog of the same owner already up is hidden
    /// first.
    void show(const QString& dialogClass, const QList<QWidget*>& contents,
              ::QDialogButtonBox* buttons, const TaskOwner& owner = TaskOwner());
    /// Close every task dialog up (each root's close message; the subtree
    /// goes with it, silently).
    void hide();
    /// Close \a owner's task dialog, if it is up.
    void hide(const TaskOwner& owner);
    /// Re-walk the dialog now (what the structure triggers do on a tick).
    void rebuild();
    /// Re-read the dirty widgets now (what the flush timer does).
    void flush();

    /// Re-read EVERY mirrored widget now, dirty or not (what the poll
    /// timer does).  The mirror's evidence that a value changed is the
    /// host's own painting, and a host that is not painting -- minimized,
    /// occluded, a collapsed TaskBox, a tab it is not showing, a session
    /// locked or its monitor asleep -- has none to give, while the client
    /// renders the panel regardless.  A picture the host is not painting
    /// is looked at too, at most once a grab interval, and one that looks
    /// as it did keeps its image id, so nothing is sent for it
    /// (docs/Sandbox.md 8.4).  One OUT OF SIGHT (a page not shown -- a
    /// served user's own panel on the desktop) at every poll: nothing
    /// announces its changes, a hidden widget's update() posts no paint.
    /// One IN SIGHT that has had no paint since its last grab -- a window
    /// that gets none -- costs its render on every host for nothing while
    /// the window is merely idle, so a look that finds nothing new doubles
    /// that picture's wait for the next -- two poll intervals, four, up to
    /// maxLookIntervalMs() -- and a look that finds a change, or the
    /// host's own paint, puts it back to every poll.  One the host IS
    /// painting is left to the flush its paint asks for.
    void poll();

    /// The longest a picture in sight that nothing paints goes unlooked
    /// at; one out of sight is looked at every poll.
    static int maxLookIntervalMs()
    {
        return 4000;
    }
    /// How long this picture waits for its next look by the poll, 0 for
    /// the next poll (tests).
    int lookIntervalMs(QWidget* widget) const
    {
        return static_cast<int>(_lookEvery.value(widget, 0));
    }

    /// How often that poll runs, 0 to leave it off.  Preferences/Fw,
    /// `PanelPollMs`; read once at `start`.
    static int defaultPollMs()
    {
        return 500;
    }
    /// How many walks ran since `start` (tests).
    int rebuildCount() const
    {
        return _rebuilds;
    }
    /// The model of a real widget, or nullptr when it is not mirrored.
    Widget* modelOf(QWidget* widget) const;
    /// Whether a real widget is mirrored as a picture (M2).
    bool isPicture(QWidget* widget) const
    {
        return _pictures.contains(widget);
    }
    int pictureCount() const
    {
        return _pictures.size();
    }
    /// The picture quotas: the longest side of a grab, the least time
    /// between two grabs of one widget, how many pictures a panel holds.
    static int maxPictureSide()
    {
        return 1024;
    }
    static int grabIntervalMs()
    {
        return 100;
    }
    static int maxPictures()
    {
        return 32;
    }
    /// How many grabs ran since `start` (tests).
    int grabCount() const
    {
        return _grabs;
    }
    /// Whether a grab the rate cap held back is still to come (tests: a
    /// count read while one is pending moves by it).
    bool grabPending() const
    {
        return _grabTimer.isActive() || !_pendingGrabs.isEmpty();
    }

    /// The counters behind sec 8's measurement (M4): what the watch
    /// cost since `start` or the last `resetStats`.  Keys: `flushes`
    /// (re-read bursts), `widgetsRead` (dirty widgets re-read),
    /// `keysRead` (bag keys read through the meta-object), `keysWritten`
    /// (keys that differed and went out), `readUs` (in the reads and the
    /// compare), `writeUs` (in the store writes, the fan-out included),
    /// `rebuilds`, `walkUs` (in the walks), `grabs`, `grabUs` (in the
    /// picture grabs, PNG encoding included).
    QVariantMap stats() const;
    void resetStats();

Q_SIGNALS:
    void shown(const QString& id);
    void hidden(const QString& id);
    void rebuilt();

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    PanelMirror();
    ~PanelMirror() override;

    struct Walk;
    /// Held by every entry point that can push to a subscriber (see stop())
    class BusyScope;
    /// Whether anything is mirrored: the panel root or a dialog root.
    bool active() const
    {
        return !_tasks.isEmpty() || !_roots.isEmpty();
    }
    /// Nothing left up: the timers stop, the picture state goes.
    void idle();
    void scheduleDialog(QWidget* window);
    void closeRoot(QWidget* window, bool announce);
    /// Release a model's descendants quietly and forget their widgets.
    void releaseDescendants(Widget* model);
    void replayMouse(QWidget* real, const QString& name, const QVariantList& args);
    void scheduleRebuild();
    void scheduleFlush();
    void markDirty(QWidget* widget);
    void onShowDialog(QWidget* view, const std::vector<QWidget*>& contents,
                      const TaskOwner& owner);
    void onRemoveDialog(const TaskOwner& owner);
    /// The task roots' entries (M5): one for each dialog up
    struct TaskRoot;
    TaskRoot* taskRootOf(const TaskOwner& owner);
    TaskRoot* taskRootById(const QString& id);
    void hideRoot(int index);
    bool allowed(const QString& dialogClass) const;
    void walk(Walk& walk);
    Widget* mirrorWidget(Walk& walk, QWidget* real, Widget* parentModel, bool& isNew);
    void buildContent(Walk& walk, QWidget* real, Widget* model, QStringList& signature);
    Layout* buildLayout(Walk& walk, QLayout* real, Widget* owner, QStringList& signature);
    Widget* newModel(QWidget* real, Widget* parentModel, bool picture);
    /// Grab a picture leaf now: its image id, or a null string when the
    /// grab was deferred (rate cap) or the widget has nothing to show.
    QString grabPicture(QWidget* real);
    void forgetPicture(QWidget* real);
    /// Whether \a real shows wherever its dialog is: visible, or hidden
    /// only by what holds the dialog -- the page of a dialog the desktop's
    /// Tasks tab does not show, a served user's (docs/TaskPanelPerView.md
    /// sec 13.5). Such a widget is never painted, so nothing but a look
    /// finds its picture changed.
    bool shownInDialog(QWidget* real) const;
    void bindModel(QWidget* real, Widget* model);
    void watchWidget(QWidget* real);
    void unwatchWidget(QWidget* real);
    void releaseModel(QWidget* real, bool announce);
    QVariantMap read(QWidget* real, Widget* model) const;
    void refresh(QWidget* real, Widget* model, bool initial, bool allowGrab = true);
    /// Arm the poll from Preferences/Fw `PanelPollMs` (0 leaves it off).
    void startPoll();
    void onModelWritten(QWidget* real, Widget* model, const QStringList& names, int source);
    void onModelRequest(QWidget* real, Widget* model, const QString& name,
                        const QVariantList& args);
    void onPanelRequest(const QString& rootId, const QString& name, const QVariantList& args);
    void onDialogRequest(QWidget* window, const QString& name, const QVariantList& args);
    void withoutBackends(const std::function<void()>& fn);

    bool _running = false;
    /// entry points on the stack, and a stop() asked for meanwhile: the
    /// outermost one to leave does it (BusyScope)
    int _busy = 0;
    bool _stopPending = false;
    bool _appFiltered = false;
    bool _walking = false;
    bool _relaying = false;
    bool _grabbing = false;
    bool _pictureCapTold = false;
    int _rebuilds = 0;
    int _grabs = 0;
    struct Stats
    {
        qint64 flushes = 0;
        qint64 polls = 0;
        qint64 widgetsRead = 0;
        qint64 keysRead = 0;
        qint64 keysWritten = 0;
        qint64 readNs = 0;
        qint64 writeNs = 0;
        qint64 rebuilds = 0;
        qint64 walkNs = 0;
        qint64 grabs = 0;
        qint64 grabNs = 0;
    };
    Stats _stats;
    QTimer _rebuildTimer;
    QTimer _flushTimer;
    QTimer _showTimer;
    QTimer _grabTimer;
    QTimer _pollTimer;
    QElapsedTimer _clock;
    /// the picture leaves, when each was last grabbed, which wait for
    /// the rate cap
    QSet<QWidget*> _pictures;
    QHash<QWidget*, qint64> _grabbedAt;
    QSet<QWidget*> _pendingGrabs;
    /// each picture's last grab: its pixels' hash and its image id, so a
    /// grab that finds nothing new encodes nothing
    QHash<QWidget*, std::pair<size_t, QString>> _grabbedAs;
    /// the pictures the host has painted since their last grab: their
    /// paint is their evidence, and the flush grabs them. One that is not
    /// here has shown nothing since, and the poll looks at it
    QSet<QWidget*> _paintedSinceGrab;
    /// the poll's looks at a picture: when the last one was, and how long
    /// the next waits (absent: the next poll)
    QHash<QWidget*, qint64> _lookedAt;
    QHash<QWidget*, qint64> _lookEvery;
    /// the task dialogs up (M5), in show order: each one's owner, class,
    /// boxes, button box and root
    QList<TaskRoot*> _tasks;
    /// the dialogs shown and waiting for their tick: their owners, boxes
    /// and button boxes
    struct PendingShow
    {
        TaskOwner owner;
        QList<QPointer<QWidget>> contents;
        QPointer<::QDialogButtonBox> buttons;
    };
    QList<PendingShow> _pendingShows;
    QPointer<Widget> _list;
    /// the top-level dialogs (M3): the windows waiting for their tick,
    /// the roots up (window -> id) and their show order
    QTimer _dialogTimer;
    QList<QPointer<QWidget>> _pendingDialogs;
    QHash<QWidget*, QString> _roots;
    QList<QWidget*> _rootOrder;
    /// a top-level dialog's owner: the view being handled at its Show
    QHash<QWidget*, TaskOwner> _dialogOwners;
    /// a root being closed: its owner, while its close goes out, so the
    /// close reaches whom its open did
    QHash<QString, TaskOwner> _closingOwners;
    /// real widget -> its model
    QHash<QWidget*, QPointer<Widget>> _models;
    /// a container model -> the signature its layout was sent with
    QHash<Widget*, QStringList> _signatures;
    QSet<QWidget*> _watched;
    QSet<QWidget*> _dirty;
    fastsignals::advanced_scoped_connection _connShow;
    fastsignals::advanced_scoped_connection _connRemove;
};

}  // namespace Fw
}  // namespace Gui

#endif  // GUI_FW_PANELMIRROR_H
