/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#ifndef GUI_DOCKWND_TRANSACTIONLOGVIEW_H
#define GUI_DOCKWND_TRANSACTIONLOGVIEW_H

#include <cstdint>
#include <map>
#include <string>
#include <vector>
#include <fastsignals/signal.h>
#include <functional>
#include <initializer_list>
#include <memory>
#include <set>
#include <QPointer>
#include <QTimer>

#include <Gui/DockWindow.h>

class QCheckBox;
class QDialog;
class QComboBox;
class QLabel;
class QLineEdit;
class QMenu;
class QAction;
class QPlainTextEdit;
class QPushButton;
class QSplitter;
class QTimer;
class QStackedWidget;
class QTabWidget;
class QTreeView;
class QTreeWidget;
class QTreeWidgetItem;

namespace App {
class Document;
class TransactionLog;
struct LogOp;
}

namespace Gui {
class TransactionListModel;
class TransactionOpsModel;
namespace DockWnd {

class TransactionDiffBar;

/** The transaction log browser (docs/TransactionLogJournal.md sec 22.2).
 *
 * A dockable, read-only view of the active document's log as the store
 * holds it: the transaction rows, the ops of the selected transaction,
 * and the value behind the selected op; on a second tab the versions
 * (sec 16.3), the manifest of the selected one, and the entry or blob
 * behind the selected manifest row. It follows the active document
 * and appends rows as commits land, so what a gtest asserts about a row
 * can be looked at in the running application. It grows into the log
 * manager as the later phases add versions, branches and restore.
 */
class TransactionLogView : public Gui::DockWindow
{
    Q_OBJECT
    /// What the row or the version chosen gave the diff bar, a line a
    /// value -- "id property before after", the two by their refs in the
    /// log -- and the ops the store handed out for it (register 1019): a
    /// row's are the sets it shows, not every op of the row. Made when
    /// asked for.
    Q_PROPERTY(QStringList diffValues READ diffValues)
    Q_PROPERTY(qint64 diffOpsRead READ diffOpsRead)

public:
    explicit TransactionLogView(Gui::Document* pcDocument, QWidget* parent = nullptr);
    ~TransactionLogView() override;

    const char* getName() const override { return "TransactionLogView"; }
    QStringList diffValues() const;
    qint64 diffOpsRead() const;
    void onUpdate() override;

private Q_SLOTS:
    void refresh();
    void onTransactionSelected();
    void onOpSelected();
    void onVersionSelected();
    void onManifestSelected();
    void onChangeSelected();
    void onKeptSelected();
    void onKeptContextMenu(const QPoint& pos);
    void onTabChanged(int index);
    void onFilterChanged(const QString& text);
    void onSnapshot();
    void onTransactionContextMenu(const QPoint& pos);
    void onVersionContextMenu(const QPoint& pos);
    void onOpContextMenu(const QPoint& pos);
    void onBranchChosen(int index);
    void onNewBranch();
    void onDeleteBranch();
    void onRenameBranch();
    void onMergeBranch();
    void onImportFile();
    void onOpenBranch();
    void onServeBranch();
    void onAccess();
    void onRequestActivated(QTreeWidgetItem* item);
    void onRequestContextMenu(const QPoint& pos);
    /// Ask the merge's preview of each request how many conflicts it finds.
    void previewRequests();
    /// Say which open documents' files another process has written.
    void checkDisks();
    void applyVisibility();
    /// Lay the graph out over the rows shown (docs/TransactionLogJournal.md sec 26).
    void layoutGraph();
    /// The context menu of the row showing `seq`, at `global`.
    void transactionMenu(int64_t seq, const QPoint& global);
    /// The seqs of the rows selected, in the order they were picked
    std::vector<int64_t> selectedSeqs() const;
    /// What row `seq` shows in `column`, empty where it is not shown
    QString rowText(int64_t seq, int column) const;
    /// Row `seq` made current, selected and scrolled to; false where it
    /// is not shown
    bool selectSeq(int64_t seq);
    /// Row `seq` selected as selectSeq() does; where the list hides it, what
    /// does is said in the status line and asked to be let go of
    void goToRow(int64_t seq);
    /// The seq of the row at the top of the list, 0 for none
    int64_t topSeq() const;
    /// The list's columns sized to what they show, the name's stretched
    void fitColumns();
    /** The list's columns as Preferences/TransactionLogView has them
     * (register 1301): which show, their order, their widths. By name: one
     * the settings do not know is where and as it is at first.
     */
    void applyColumns();
    /// The order and the widths the user left, into the settings
    void saveColumns();
    /// Which columns show, and "Reset columns"
    void onHeaderContextMenu(const QPoint& pos);
    /// Every column's text of row `seq` that has one, a line each
    QStringList rowFields(int64_t seq) const;

public Q_SLOTS:
    /// Merge branch `name` into the one the document is on
    /// (docs/TransactionLogJournal.md sec 28): the preview in a dialog where each
    /// conflict gets a side, then the merge.
    void mergeBranch(const QString& name);
    /// A save of document `doc` stopped at the merge of what another process
    /// saved into its file (docs/TransactionLogJournal.md sec 29.8): the panel shows
    /// that document and puts branch `branch` to mergeBranch().
    void mergeSaved(const QString& doc, const QString& branch);
    /// Apply log rows to the branch the document is on, as a step of its
    /// own (docs/TransactionLogJournal.md sec 31.12): `seqs` is their numbers,
    /// comma-separated. The preview, a side for each conflict, the pick.
    void applyRows(const QString& seqs);
    /// Undo rows of the branch the document is on as one step
    /// (docs/TransactionLogJournal.md sec 24.4, 33.13): `seqs` is their numbers,
    /// comma-separated. A refusal is said in the status line.
    void undoRows(const QString& seqs);
    /// Roll back the merge undone at the head of the branch the document
    /// is on (docs/TransactionLogJournal.md sec 31.21, 31.23): asked first, since
    /// the rows leave the log and the merge can no longer be redone.
    void rollBackMerge();
    /** Squash the rows up to version `version` (docs/TransactionLogJournal.md
     * sec 16.7): the version to squash from is chosen from those behind it
     * on its history, and after a confirmation the rows between the two
     * become one. A refusal of the log's is shown in the status line.
     */
    void squashTo(qlonglong version);
    /// The document made what the version was; what kept what it had said
    void restoreTo(qlonglong version);
    /** Bring another copy of this file in as a branch, then merge it
     * (docs/TransactionLogJournal.md sec 30.13, 30.14): the copy's rows since the
     * two parted are imported as a branch named after it, and that branch
     * is put to mergeBranch() -- the preview, a side for each conflict, the
     * merge, or nothing. `branch` names the copy's branch; empty, the one
     * its file reopens on, chosen from a list when it has more than one
     * with something to bring.
     */
    void importFile(const QString& path, const QString& branch);
    /** Bring in a file a client of the served document sent
     * (docs/TransactionLogJournal.md sec 30.20 H6, 30.23): request `id` of
     * Gui::SceneRequests, which until now was kept and not read. It is
     * imported as importFile() imports any file, the import's record naming
     * who sent it, and put to the merge; the file itself is then dropped.
     */
    void bringRequest(qulonglong id);
    /// bringRequest() without the merge (sec 30.29): the file becomes a
    /// branch, which waits in the list as any imported branch does.
    void bringRequestOnly(qulonglong id);
    /// Write the bytes of sent file `id` to `path`, as they came: to look
    /// at somewhere else before anything of it is brought in here.
    void saveRequestAs(qulonglong id, const QString& path);
    /// Refuse a request: a sent file not yet read (`id`) is dropped unread.
    void dropRequest(qulonglong id);
    /// dropRequest() of every sent file that waits.
    void dropAllRequests();
    /// Refuse a request that is a branch: the branch is deleted.
    void deleteRequest(const QString& branch);
    /** Read again the sent file that branch `branch` was brought in from
     * (sec 30.38): an import that stopped at a row it could not apply left
     * the file held and the branch short, and goes on from that row.
     * `from` is the copy's branch it came from.
     */
    void bringAgain(const QString& branch, const QString& from);
    /** Keep in the file a value a recompute wrote, which a save otherwise
     * leaves out of the history (docs/TransactionLogJournal.md sec 32.11): the one
     * property `prop` of object `cid` has at row `seq` -- every such
     * property of it where `prop` is empty -- or let it go again.
     */
    void keepValue(qlonglong seq, qlonglong cid, const QString& prop, bool keep);
    /// Keep every value of object `cid` the log has and will have, or stop.
    void keepObject(qlonglong cid, bool keep);
    /// keepValue() of every object selected, as each is at row `seq`.
    void keepSelectedAt(qlonglong seq, bool keep);
    /// Let go of the kept value `ref`, as the list of the kept names it:
    /// whether a row still names it or not.
    void releaseValue(const QString& ref);

protected:
    void showEvent(QShowEvent*) override;
    void hideEvent(QHideEvent*) override;
    void resizeEvent(QResizeEvent*) override;

private:
    /// The rows another row's menu goes to (register 1301): the step an undo
    /// or a redo took, the last step a merge brought, the undo that took a
    /// step back
    struct Related
    {
        int64_t seq {0};
        QString text;   ///< the menu's entry
    };
    std::vector<Related> relatedRows(int64_t seq) const;
    /// Where the list stands, by seq: the rows selected, the row current
    /// and the row at the top -- what a reset or a document left and come
    /// back to keeps (register 343)
    struct Place
    {
        std::vector<int64_t> selected;
        int64_t current {0};
        int64_t top {0};
    };
    Place placeNow() const;
    /// `place` put back where its rows are shown; `quiet`, with no new
    /// selection said -- the panes keep what they show
    void restorePlace(const Place& place, bool quiet);
    /// The three panes side by side when the panel is wide, one above the
    /// other when it is tall (334): judged by its shape, wherever it is --
    /// docked on any side, floating, tabbed, an overlay -- and only past a
    /// margin, so a resize near the line does not flip it back and forth.
    void judgeShape();
    /// The sizes the user left for the orientation the panes have now.
    void restorePanes();
    void savePanes();
    void attach(App::Document* doc);
    void detach();
    void reload();
    /** reload(), for a panel that is shown. A hidden one lets go of the rows
     * and of the store they are read from, which the document may be about to
     * replace, and reads as it is shown (register 840): nothing of a history
     * is read for an open document whose panel nobody looks at.
     */
    void reloadWhenShown();
    /// The rows, the versions and what the panes say of them, emptied
    void clearRows();
    void appendTransactions(int64_t fromSeq);
    /// The row's summary in words, the Name's tooltip (register 649 item 8)
    QString rowSummary(int64_t seq);
    /** What a record -- a grey row, one that changed nothing -- is, in
     * sentences a user can read (register 960): the Name's and the Kind's
     * tooltip, and what the value pane begins with when it is selected.
     */
    QString recordText(int64_t seq) const;
    /// The rows' summaries made so far (rowSummary), let go of on a reload
    /// or a rename
    std::map<int64_t, QString> _summaries;
    bool eventFilter(QObject* obj, QEvent* ev) override;
    /// The ops of the rows (seq, parent) as a tree by owner (register 649)
    void showOps(const std::vector<std::pair<int64_t, int64_t>>& rows);
    /// In the 3D view (sec 32.10): what row `seq` made of every value it
    /// set, and the version at row `seq` against the document as it is.
    void showRowDiff(int64_t seq);
    void showVersionDiff(int64_t seq);
    /// The whole of the row or the version selected, to the diff bar: of
    /// it the view shows the objects chosen (sec 32.13).
    void showWhole();
    void refreshVersions();
    /// The list of the kept (sec 32.12): each value kept by itself, and
    /// under each object kept the values the log has of it.
    void refreshKept();
    /// refreshKept(), and what the tab shown says of what is selected.
    void keptChanged();
    /// onKeptSelected(), the item there: the value it keeps.
    void showKept(QTreeWidgetItem* item);
    /// previewRequests() unguarded.
    void previewRequestsNow();
    /// The value behind `ref` as the store holds it, under `label`.
    QString valueText(const QString& label, const QString& ref) const;
    /// The branch switcher's items (docs/TransactionLogJournal.md sec 26).
    void refreshBranches();
    /// The request list (sec 30.20 H2): files sent and not read, and the
    /// branches an import made that this branch has not taken.
    void refreshRequests();
    /// The name of the branch the document is on; empty with no log
    QString currentBranchName() const;
    /// importFile() with who sent the file; false when nothing came.
    /// `sent` is the row of a file the log holds (sec 30.29), whose bytes
    /// `path` is a copy of: it is then brought in as that file. Without
    /// `merge` the branch is left for later.
    bool importFrom(const QString& path, const QString& branch, const QString& sender,
                    qulonglong sent = 0, bool merge = true);
    /// Bring in sent file `id`, with the merge or without.
    void bringSent(qulonglong id, bool merge);
    /// Ask for a new branch's name and make it from `version`, else `seq`,
    /// else the current head.
    void createBranch(int64_t version, int64_t seq);
    void showManifest(int64_t num);
    /** Show a merge's preview beside the document, which stays in reach,
     * and wait for its answer (docs/TransactionLogJournal.md sec 32.15). `said`
     * is what the preview says and `preview` makes it again: asked when
     * the document changes, and where it then says another thing, `stale`
     * is called. Returns the dialog's result -- rejected where the
     * document left the panel meanwhile.
     */
    int askBeside(QDialog& dialog, const std::string& said,
                  const std::function<std::string()>& preview,
                  const std::function<void()>& stale);
    /// A merge is being looked at: brought to the front, and said.
    bool mergeIsOpen();
    void updateStatus();
    /// The document is a pinned version (sec 27.22): the panel shows it and
    /// changes nothing of it (sec 37.7 item 16).
    bool pinned() const;
    /// Grey every entry of `menu` but those in `reading` when pinned.
    void pinMenu(QMenu& menu, std::initializer_list<QAction*> reading) const;
    /** `f`, what a timer or a signal runs: a log that cannot be read -- a
     * store of another layout, a broken file -- is said in the status line,
     * never left to the event loop. */
    template<class F>
    void guarded(F&& f);
    /// What the last read of the log failed with; empty when it did not.
    QString _readError;
    App::TransactionLog* log() const;
    void scheduleRefresh();
    /// A reload on the refresh timer (sec 37.7 item 14).
    void scheduleReload();
    /// Name the rows' objects again (register 649), on the next turn
    void scheduleRelabel();
    void relabelRows();

    App::Document* _doc {nullptr};
    int64_t _lastSeq {0};
    int64_t _lastVersion {0};
    /// What the versions list was built from -- each version's number,
    /// kind, name, cause and comment: rebuilt when it differs, so that a
    /// comment or a name given from Python or a client shows too
    std::string _versionsKey;
    bool _stale {true};
    QTimer _refreshTimer;
    std::vector<fastsignals::scoped_connection> _connections;
    fastsignals::scoped_connection _connActiveDoc;
    fastsignals::scoped_connection _connDeleteDoc;
    fastsignals::scoped_connection _connNewDoc;
    fastsignals::scoped_connection _connRestoreDoc;
    fastsignals::scoped_connection _connRequests;
    fastsignals::scoped_connection _connServed;
    /// What the preview said of a request, by branch: the head it was
    /// asked of, this branch's head then, and the conflicts -- -2 for a
    /// branch with nothing to give, which is no request.
    struct Previewed
    {
        int64_t theirs {0};
        int64_t ours {0};
        int conflicts {-1};
    };
    std::map<std::string, Previewed> _previewed;
    QTimer _previewTimer;
    /// Looks at the files of the open documents (sec 29.8): one written by
    /// another process is said once, and merged by the next save.
    QTimer _diskTimer;
    /// and whether as another document
    std::map<std::string, bool> _toldElsewhere;
    bool _fillingBranches {false};

    QLabel* _status {nullptr};
    /// the status's: the log's file, which its tooltip ends with
    QAction* _copyPath {nullptr};
    QLineEdit* _filter {nullptr};
    QPushButton* _snapshot {nullptr};
    QComboBox* _branch {nullptr};
    QPushButton* _newBranch {nullptr};
    QPushButton* _deleteBranch {nullptr};
    QPushButton* _renameBranch {nullptr};
    QPushButton* _mergeBranch {nullptr};
    QPushButton* _importFile {nullptr};
    QTreeWidget* _requests {nullptr};
    QPushButton* _openBranch {nullptr};
    QPushButton* _serveBranch {nullptr};
    QPushButton* _access {nullptr};
    QCheckBox* _allBranches {nullptr};
    QCheckBox* _hideRecords {nullptr};
    QCheckBox* _showLogins {nullptr};
    /// Only the rows whose ops name an object selected (register 649)
    QCheckBox* _onlySelection {nullptr};
    fastsignals::scoped_connection _connSelection;
public:
    /// The graph column's lanes, nodes and labels per row, for its delegate.
    struct GraphLayout;
private:
    std::unique_ptr<GraphLayout> _graph;
    /// The three panes: the transactions and versions, the detail, the value
    QSplitter* _panes {nullptr};
    bool _panesSized {false};
    bool _dockWatched {false};
    QTabWidget* _tabs {nullptr};
    QStackedWidget* _detail {nullptr};
    /// The transaction rows: a view on a model over the store, which keeps
    /// a skeleton of every row and the texts of those shown (register 343)
    QTreeView* _transactions {nullptr};
    Gui::TransactionListModel* _txnModel {nullptr};
    /// Across a reset of the rows: where the list stood
    Place _keep;
    /// Off while the rows are another document's
    bool _keepPlace {true};
    /// The document whose rows the model holds
    const App::Document* _modelDoc {nullptr};
    /// A filter text's scan longer than a moment says so on the status line
    QTimer* _scanCue {nullptr};
    bool _scanCueShown {false};
    /// Where each document's list stood when the panel left it, put back
    /// when it comes back (by name; dropped with it)
    std::map<std::string, Place> _placeOf;
    /// The graph, a pane of its own beside the list (sec 26.7): a second
    /// view on the list's model and selection, scrolled with it.
    QTreeView* _graphView {nullptr};
    /// The list's columns, or their settings, being set by the panel itself
    bool _settingColumns {false};
    QTimer* _columnsCue {nullptr};
    /// The settings changed elsewhere: read again
    fastsignals::scoped_connection _connColumns;
    QTreeView* _ops {nullptr};
    Gui::TransactionOpsModel* _opsModel {nullptr};
    /// The owners opened since the tree was filled: the group of an
    /// object's own properties opens with it the first time, and is as the
    /// user leaves it from then on
    std::set<qlonglong> _opsOpened;
    /// The nodes under `parent` that go across the columns do. Not from
    /// inside the view's own layout, as from rowsInserted: both this and an
    /// expand lay the tree out, and one within the other has every row
    /// twice (register 1302)
    void spanOps(const QModelIndex& parent);
    /// An owner read, its own properties' group opened, and then it
    void openOpsOwner(const QModelIndex& owner);
    /// What a save keeps (sec 32.11), read for the ops' Derived cells
    bool _keptRead {false};
    std::set<std::string> _keptValueSet;
    std::set<long> _keptObjectSet;
    QString derivedText(const App::LogOp& op);
    QTreeWidget* _versions {nullptr};
    QTreeWidget* _manifest {nullptr};
    /// What a version is not now, by object and property (sec 32.13)
    QTreeWidget* _changes {nullptr};
    QTreeWidget* _kept {nullptr};
    /// What the list of the kept says, to rebuild it only when that moves.
    QString _keptSaid;
    QPlainTextEdit* _value {nullptr};
    /// The op selected, before against after, in the 3D view (sec 32.9)
    TransactionDiffBar* _diffBar {nullptr};
    struct Whole;
    std::unique_ptr<Whole> _whole;
    /// The merge being looked at, while one is (sec 32.15)
    QPointer<QDialog> _mergeDialog;
    /// The document the merge looked at is of (sec 37.7 item 15)
    App::Document* _mergeDoc {nullptr};
    /// The lists are to be rebuilt whole at the next refresh.
    bool _reloadWanted {false};
    bool _relabelWanted {false};
    /// The status when the reload was asked for (scheduleReload)
    QString _statusBeforeReload;
};

} // namespace DockWnd
} // namespace Gui

#endif // GUI_DOCKWND_TRANSACTIONLOGVIEW_H
