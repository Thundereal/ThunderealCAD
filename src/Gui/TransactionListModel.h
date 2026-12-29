// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 ****************************************************************************/

#ifndef GUI_TRANSACTIONLISTMODEL_H
#define GUI_TRANSACTIONLISTMODEL_H

#include <cstdint>
#include <functional>
#include <list>
#include <functional>
#include <list>
#include <map>
#include <set>
#include <unordered_map>
#include <vector>

#include <QAbstractTableModel>
#include <QColor>
#include <QString>

#include <App/TransactionStore.h>
#include <FCGlobal.h>

namespace Gui
{

/** The transaction panel's list of rows, over the document's log store
 * (register 343; docs/TransactionLogJournal.md).
 *
 * A list of a widget item per row held about 4.4 KB a row, every row,
 * rebuilt on each reload: tens of MB for a long history. This model keeps
 * of every row its skeleton only (App::LogRowHead: its place in the graph
 * and what the filters ask, some 50 bytes), the rows shown -- the visible
 * order, newest first, as seqs -- and the texts of the rows the views ask
 * for, read from the store in blocks and let go of beyond a few. A row's
 * script is never kept: its tooltip and the panel's value read it when
 * asked.
 *
 * A row is addressed by its seq, never by its row number: rowOf() and
 * seqAt(). A reload is a reset; rows the store has beyond those known come
 * in as rows put in at the top where that is all that changed, and as a
 * reset otherwise. A filter text is matched by a scan of the store, sliced
 * from the event loop; a newer text cancels the one running.
 *
 * The columns, roles and texts are the panel's own (TransactionLogView),
 * translated in its context: the list looks as it did.
 */
class GuiExport TransactionListModel: public QAbstractTableModel
{
    Q_OBJECT
    // read by the tests through the views (txn-list-scales.py)
    Q_PROPERTY(qint64 rowsRead READ rowsRead)
    Q_PROPERTY(int blocksHeld READ blocksHeld)
    Q_PROPERTY(bool scanning READ scanning)

public:
    enum Column
    {
        ColGraph,
        ColSeq,
        ColKind,
        ColOrigin,
        ColName,
        ColAuthor,
        ColTime,
        ColParent,
        ColInverts,
        ColMerged,
        ColBranch,
        ColObjects,   ///< the objects the row's ops name (register 649)
        ColView,      ///< the view the row was made in (register 649)
        ColCount
    };
    /// on ColSeq: the seq; on ColName: the script, read from the store
    static constexpr int RoleSeq = Qt::UserRole;
    static constexpr int RoleScript = Qt::UserRole;
    static constexpr int RoleParent = Qt::UserRole + 1;   ///< on ColParent
    static constexpr int RoleBranch = Qt::UserRole + 2;   ///< on ColBranch
    static constexpr int RoleRecord = Qt::UserRole + 3;   ///< on ColKind: no op
    static constexpr int RoleMerged = Qt::UserRole + 4;   ///< on ColMerged
    /// on ColName: the name as logged; what is shown says "Undo" or "Redo"
    /// before that of a step a plain undo or redo took back or made again
    static constexpr int RoleName = Qt::UserRole + 5;

    /// What the visible order shows
    struct Filters
    {
        /// matched against the columns in `columns`, every object's names
        /// and the script
        QString text;
        bool allBranches = true;   ///< else only the current branch's chain
        bool hideRecords = false;
        bool showLogins = false;
        /// only the rows whose ops name one of `selected` (register 649)
        bool onlySelection = false;
        std::set<long> selected;
        std::set<int> columns;   ///< those shown (register 1301); none: all
        bool operator==(const Filters& o) const
        {
            return text == o.text && columns == o.columns && allBranches == o.allBranches
                && hideRecords == o.hideRecords && showLogins == o.showLogins
                && onlySelection == o.onlySelection && selected == o.selected;
        }
    };

    /** How the Objects and View columns name what a row kept (register
     * 649): the panel's, over its document as it is now. `object` gives an
     * object's text for its id and the internal name an op carried, and
     * its internal name in `name`; `view` a view's text for its identity.
     */
    struct Namer
    {
        std::function<QString(long cid, const std::string& cname, QString* name)> object;
        std::function<QString(const QString& view)> view;
    };
    void setNamer(Namer namer)
    {
        _namer = std::move(namer);
    }
    /// The objects and views named again -- one renamed or deleted: their
    /// columns change, and a filter text is matched again
    void relabel();
    /// The objects a row names: id, whether only its view provider, and
    /// the internal name a create or remove op carried
    struct RowObject
    {
        long cid = 0;
        bool viewOnly = false;
        std::string cname;
    };
    /// The objects of a row, from the store (its block's, where held)
    std::vector<RowObject> rowObjects(int64_t seq) const;
    /// The view identity a row kept ("3d", "page:12", ...), empty for none
    QString rowView(int64_t seq) const;
    /// The name the list shows a row under, filtered away or not, also of one
    /// before those read
    QString rowName(int64_t seq) const;
    /// What row `seq` has in `column`, filtered away or not
    QString cellText(int64_t seq, int column) const;
    /// The objects shown in a row's Objects cell; the rest are counted
    static constexpr int ObjectsShown = 3;
    /// The names a row's tooltip lists, each at most TipLineWidth long; the
    /// rest are counted (register 649 item 12: a row of hundreds of objects
    /// ran past the screen). The filter still matches every one.
    static constexpr int TipNames = 20;
    static constexpr int TipLineWidth = 80;
    /// \a line cut to TipLineWidth, "..." at its end where cut
    static QString clipTipLine(const QString& line);

    explicit TransactionListModel(QObject* parent = nullptr);
    ~TransactionListModel() override;

    /// The store read, or none; `head` gives the current branch's head for
    /// the chain filter. Takes effect at the next reload().
    void setStore(App::TransactionStore* store, std::function<int64_t()> head = {});
    /// The colour a record's texts are drawn in (the list's disabled text)
    void setRecordColour(const QColor& colour);

    /// Every row read again, or those from row `from` on: a reset
    void reload(int64_t from = 0);
    /// The rows the store has beyond those known: put in at the top where
    /// that is all that changed, a reset otherwise
    void append();
    /// What is shown. A change of text starts a scan, unless empty; the
    /// rest takes effect now
    void setFilters(const Filters& filters);
    const Filters& filters() const
    {
        return _filters;
    }
    /// The rows shown computed again with the same filters -- the branch's
    /// head may have moved: a reset where they changed, nothing else
    void refilter();
    /// A filter text being matched still
    bool scanning() const
    {
        return _scan.running;
    }
    /// Run the scan in progress to its end now (tests)
    void finishScan();

    /// The row showing `seq`, -1 where it is not shown
    int rowOf(int64_t seq) const;
    /// What keeps `seq` out of the rows shown, 0 for nothing: bits of these
    enum Hides
    {
        HidesText = 1,        ///< the filter text does not match it
        HidesBranch = 2,      ///< it is not in the current branch's history
        HidesRecord = 4,      ///< it is a record, and those are hidden
        HidesSelection = 8,   ///< it touches no object selected
        HidesLogin = 16
    };
    int hiddenBy(int64_t seq) const;
    /// The seq a row shows, 0 for none
    int64_t seqAt(int row) const;
    /// The skeleton of a row, nullptr if the store has no such row
    const App::LogRowHead* rowHead(int64_t seq) const;
    /// A row's script, from the store
    QString script(int64_t seq) const;
    /// The seqs shown, top to bottom (newest first)
    const std::vector<int64_t>& visibleSeqs() const
    {
        return _order;
    }
    /// Every row's skeleton, oldest first
    const std::vector<App::LogRowHead>& rowHeads() const
    {
        return _heads;
    }
    int64_t lastSeq() const
    {
        return _heads.empty() ? 0 : _heads.back().seq;
    }

    /// Rows whose texts were read from the store, since the last reload
    qint64 rowsRead() const
    {
        return _rowsRead;
    }
    /// Blocks of texts held now
    int blocksHeld() const
    {
        return static_cast<int>(_blocks.size());
    }
    static constexpr int BlockRows = 256;
    static constexpr int BlocksKept = 8;
    static constexpr int ScanRows = 1024;

    int rowCount(const QModelIndex& parent = QModelIndex()) const override;
    int columnCount(const QModelIndex& parent = QModelIndex()) const override;
    QVariant data(const QModelIndex& index, int role = Qt::DisplayRole) const override;
    QVariant headerData(int section, Qt::Orientation orientation,
                        int role = Qt::DisplayRole) const override;

Q_SIGNALS:
    /// A filter text's scan has begun; the rows shown stay as they were
    void scanStarted();
    /// A filter text's scan is done and the rows shown follow it
    void scanFinished();

private:
    /// The texts of a row, as its columns show them
    struct Texts
    {
        QString kind;
        QString origin;
        QString name;
        QString shown;   ///< the Name cell
        QString author;
        QString authorTip;
        QString time;
        int64_t inverts = 0;
        std::vector<RowObject> objects;
        QString view;
    };
    /// The rows' objects into texts `made` of rows `first`..`last` (indices)
    void readObjects(std::vector<Texts>& made, std::size_t first, std::size_t last) const;
    /// The Name cells of the undo and redo rows among `made` (register 1301)
    void nameInverses(std::vector<Texts>& made, std::size_t first) const;
    /// The Objects cell (`all` false), or every object a line (true)
    QString objectsText(const Texts& t, bool all) const;
    /// Every object's text and internal name: what a filter text matches
    QString objectNames(const Texts& t) const;
    QString viewText(const Texts& t) const;
    Namer _namer;
    void readMaps();
    std::size_t indexOf(int64_t seq) const;
    const Texts* texts(std::size_t index) const;
    Texts makeTexts(const App::LogTransaction& t) const;
    QString columnText(const App::LogRowHead& h, const Texts& t, int column) const;
    bool matches(const App::LogRowHead& h, const Texts& t, const QString& script) const;
    std::vector<int64_t> computeOrder() const;
    void startScan();
    void scanSlice(int generation);

    App::TransactionStore* _store = nullptr;
    std::function<int64_t()> _head;
    QColor _recordColour;
    Filters _filters;

    std::vector<App::LogRowHead> _heads;   // oldest first, by seq
    std::vector<int64_t> _order;           // shown, newest first

    std::map<int64_t, App::LogUser> _users;
    std::map<int64_t, App::LogSession> _sessions;
    std::map<int64_t, QString> _branches;

    mutable std::unordered_map<std::size_t, std::vector<Texts>> _blocks;   // by index / BlockRows
    mutable std::list<std::size_t> _lru;   // most recent first
    mutable qint64 _rowsRead = 0;

    // the rows a filter text matched (seqs); valid for `matchedText`
    std::set<int64_t> _matched;
    QString _matchedText;
    struct Scan
    {
        bool running = false;
        int generation = 0;
        QString text;
        std::size_t next = 0;   // index into _heads
        std::set<int64_t> found;
    } _scan;
};

}  // namespace Gui

#endif  // GUI_TRANSACTIONLISTMODEL_H
