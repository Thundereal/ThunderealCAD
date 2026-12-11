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

#include "PreCompiled.h"

#include <algorithm>

#include <QCoreApplication>
#include <QDateTime>
#include <QTimer>

#include <Base/Console.h>
#include <Base/Exception.h>

#include "TransactionListModel.h"

FC_LOG_LEVEL_INIT("TransactionLog", true, true)

using namespace Gui;

namespace
{
//! the panel's own translation context: its texts are translated there
QString tr(const char* text)
{
    return QCoreApplication::translate("Gui::DockWnd::TransactionLogView", text);
}
}  // namespace

TransactionListModel::TransactionListModel(QObject* parent)
    : QAbstractTableModel(parent)
{}

TransactionListModel::~TransactionListModel() = default;

void TransactionListModel::setStore(App::TransactionStore* store, std::function<int64_t()> head)
{
    _store = store;
    _head = std::move(head);
}

void TransactionListModel::setRecordColour(const QColor& colour)
{
    _recordColour = colour;
}

void TransactionListModel::readMaps()
{
    _users.clear();
    _sessions.clear();
    _branches.clear();
    if (!_store) {
        return;
    }
    for (auto& u : _store->users()) {
        _users[u.id] = u;
    }
    for (auto& s : _store->sessions()) {
        _sessions[s.id] = s;
    }
    for (const auto& b : _store->branches()) {
        _branches[b.id] = QString::fromStdString(b.name);
    }
}

void TransactionListModel::reload()
{
    beginResetModel();
    _heads.clear();
    _order.clear();
    _blocks.clear();
    _lru.clear();
    _rowsRead = 0;
    if (_store) {
        try {
            readMaps();
            _heads = _store->rowHeads(0);
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction list: " << e.what());
            _heads.clear();
        }
    }
    // a filter text's rows are matched again: the store is another one, or
    // changed under it
    _matched.clear();
    _matchedText.clear();
    _order = computeOrder();
    endResetModel();
    if (!_filters.text.isEmpty()) {
        startScan();
    }
}

void TransactionListModel::append()
{
    if (!_store) {
        return;
    }
    std::vector<App::LogRowHead> fresh;
    try {
        fresh = _store->rowHeads(lastSeq() + 1);
        if (fresh.empty()) {
            return;
        }
        readMaps();
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction list: " << e.what());
        return;
    }
    // the last block's range grows: read again when asked
    if (!_heads.empty()) {
        const std::size_t last = (_heads.size() - 1) / BlockRows;
        _blocks.erase(last);
        _lru.remove(last);
    }
    const std::size_t first = _heads.size();
    _heads.insert(_heads.end(), fresh.begin(), fresh.end());
    // a filter text: the new rows matched now, they are few
    if (!_filters.text.isEmpty() && _matchedText == _filters.text) {
        try {
            const auto rows =
                _store->transactionsBetween(fresh.front().seq, fresh.back().seq, true);
            for (const auto& t : rows) {
                const std::size_t i = indexOf(t.seq);
                if (i < first) {
                    continue;
                }
                if (matches(_heads[i], makeTexts(t), QString::fromStdString(t.script))) {
                    _matched.insert(t.seq);
                }
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction list: " << e.what());
        }
    }
    std::vector<int64_t> order = computeOrder();
    // only new rows on top of what was shown: put in; anything else -- a
    // branch's chain moved, a merge showed rows below -- a reset
    const std::size_t added = order.size() >= _order.size() ? order.size() - _order.size() : 0;
    bool onTop = order.size() >= _order.size()
        && std::equal(_order.begin(), _order.end(), order.begin() + added);
    for (std::size_t k = 0; onTop && k < added; ++k) {
        onTop = indexOf(order[k]) >= first;
    }
    if (onTop) {
        if (added > 0) {
            beginInsertRows(QModelIndex(), 0, static_cast<int>(added) - 1);
            _order = std::move(order);
            endInsertRows();
        }
    }
    else {
        beginResetModel();
        _order = std::move(order);
        endResetModel();
    }
}

void TransactionListModel::setFilters(const Filters& filters)
{
    if (filters == _filters) {
        return;
    }
    const bool textChanged = filters.text != _filters.text;
    _filters = filters;
    if (textChanged) {
        _scan.running = false;
        ++_scan.generation;
        if (!_filters.text.isEmpty()) {
            // the rows shown stay as they are until the scan is done
            startScan();
            return;
        }
        _matched.clear();
        _matchedText.clear();
    }
    beginResetModel();
    _order = computeOrder();
    endResetModel();
}

void TransactionListModel::refilter()
{
    std::vector<int64_t> order = computeOrder();
    if (order == _order) {
        return;
    }
    beginResetModel();
    _order = std::move(order);
    endResetModel();
}

void TransactionListModel::startScan()
{
    _scan.running = true;
    const int generation = ++_scan.generation;
    _scan.text = _filters.text;
    _scan.next = 0;
    _scan.found.clear();
    QTimer::singleShot(0, this, [this, generation] { scanSlice(generation); });
    Q_EMIT scanStarted();
}

void TransactionListModel::scanSlice(int generation)
{
    if (!_scan.running || generation != _scan.generation) {
        return;   // a newer text, or none
    }
    if (_store && _scan.next < _heads.size()) {
        const std::size_t end = std::min(_heads.size(), _scan.next + ScanRows);
        try {
            const auto rows = _store->transactionsBetween(_heads[_scan.next].seq,
                                                          _heads[end - 1].seq, true);
            for (const auto& t : rows) {
                const std::size_t i = indexOf(t.seq);
                if (i >= _heads.size()) {
                    continue;
                }
                if (matches(_heads[i], makeTexts(t), QString::fromStdString(t.script))) {
                    _scan.found.insert(t.seq);
                }
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction list: " << e.what());
        }
        _scan.next = end;
        if (_scan.next < _heads.size()) {
            QTimer::singleShot(0, this, [this, generation] { scanSlice(generation); });
            return;
        }
    }
    _scan.running = false;
    _matched = std::move(_scan.found);
    _scan.found.clear();
    _matchedText = _scan.text;
    beginResetModel();
    _order = computeOrder();
    endResetModel();
    Q_EMIT scanFinished();
}

void TransactionListModel::finishScan()
{
    while (_scan.running) {
        scanSlice(_scan.generation);
    }
}

std::vector<int64_t> TransactionListModel::computeOrder() const
{
    std::set<int64_t> chain;
    if (!_filters.allBranches && _store && _head) {
        try {
            for (int64_t seq : _store->chainSeqs(_head()))
                chain.insert(seq);
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction list: " << e.what());
        }
    }
    const bool byText = !_filters.text.isEmpty();
    // a text not matched yet shows what the last one matched, which is
    // none for a first text: the rows stay until the scan is done
    const bool textKnown = _matchedText == _filters.text;
    std::vector<int64_t> order;
    order.reserve(_heads.size());
    for (auto it = _heads.rbegin(); it != _heads.rend(); ++it) {
        const App::LogRowHead& h = *it;
        if (byText) {
            if (textKnown ? _matched.count(h.seq) == 0
                          : (!_matchedText.isEmpty() && _matched.count(h.seq) == 0)) {
                continue;
            }
        }
        if (!_filters.allBranches && _store && _head && chain.count(h.seq) == 0) {
            continue;
        }
        if (_filters.hideRecords && h.record) {
            continue;
        }
        // a login is hidden unless asked for (sec 30.6 U2)
        if (!_filters.showLogins && h.login) {
            continue;
        }
        order.push_back(h.seq);
    }
    return order;
}

std::size_t TransactionListModel::indexOf(int64_t seq) const
{
    auto it = std::lower_bound(_heads.begin(), _heads.end(), seq,
                               [](const App::LogRowHead& h, int64_t s) { return h.seq < s; });
    if (it == _heads.end() || it->seq != seq) {
        return _heads.size();
    }
    return static_cast<std::size_t>(it - _heads.begin());
}

int TransactionListModel::rowOf(int64_t seq) const
{
    // the order is newest first: seqs descending
    auto it = std::lower_bound(_order.begin(), _order.end(), seq, std::greater<int64_t>());
    if (it == _order.end() || *it != seq) {
        return -1;
    }
    return static_cast<int>(it - _order.begin());
}

int64_t TransactionListModel::seqAt(int row) const
{
    return row >= 0 && row < static_cast<int>(_order.size()) ? _order[row] : 0;
}

const App::LogRowHead* TransactionListModel::rowHead(int64_t seq) const
{
    const std::size_t i = indexOf(seq);
    return i < _heads.size() ? &_heads[i] : nullptr;
}

QString TransactionListModel::script(int64_t seq) const
{
    if (!_store) {
        return {};
    }
    try {
        return QString::fromStdString(_store->script(seq));
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction list: " << e.what());
        return {};
    }
}

TransactionListModel::Texts TransactionListModel::makeTexts(const App::LogTransaction& t) const
{
    Texts x;
    x.kind = QString::fromStdString(t.kind);
    x.origin = QString::fromStdString(t.origin);
    x.name = QString::fromStdString(t.name);
    // A name a login verified, or the desktop's, stands alone; one nothing
    // verified says so beside it (sec 30.6).
    auto s = _sessions.find(t.session);
    const App::LogSession session = s != _sessions.end() ? s->second : App::LogSession();
    auto u = _users.find(session.user);
    const App::LogUser author = u != _users.end() ? u->second : App::LogUser();
    x.author = QString::fromStdString(author.name);
    if (author.kind == "invited" || author.kind == "declared" || author.kind == "enrolled") {
        x.author += QStringLiteral(" (%1)").arg(QString::fromStdString(author.kind));
    }
    x.authorTip = tr("%1 user, session %2")
                      .arg(QString::fromStdString(author.kind))
                      .arg(session.id);
    if (!session.access.empty()) {
        x.authorTip += tr(", admitted with %1 access").arg(QString::fromStdString(session.access));
    }
    x.time = QDateTime::fromMSecsSinceEpoch(static_cast<qint64>(t.time * 1000))
                 .toString(QStringLiteral("HH:mm:ss.zzz"));
    x.inverts = t.inverts;
    return x;
}

const TransactionListModel::Texts* TransactionListModel::texts(std::size_t index) const
{
    if (index >= _heads.size() || !_store) {
        return nullptr;
    }
    const std::size_t block = index / BlockRows;
    auto it = _blocks.find(block);
    if (it == _blocks.end()) {
        const std::size_t first = block * BlockRows;
        const std::size_t last = std::min(_heads.size(), first + BlockRows) - 1;
        std::vector<Texts> made(last - first + 1);
        try {
            for (const auto& t :
                 _store->transactionsBetween(_heads[first].seq, _heads[last].seq, false)) {
                const std::size_t i = indexOf(t.seq);
                if (i >= first && i <= last) {
                    made[i - first] = makeTexts(t);
                }
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction list: " << e.what());
        }
        _rowsRead += static_cast<qint64>(made.size());
        it = _blocks.emplace(block, std::move(made)).first;
        _lru.push_front(block);
        while (_lru.size() > static_cast<std::size_t>(BlocksKept)) {
            _blocks.erase(_lru.back());
            _lru.pop_back();
        }
    }
    else if (_lru.front() != block) {
        _lru.remove(block);
        _lru.push_front(block);
    }
    return &it->second[index - block * BlockRows];
}

QString TransactionListModel::columnText(const App::LogRowHead& h, const Texts& t,
                                         int column) const
{
    switch (column) {
        case ColSeq:
            return QString::number(h.seq);
        case ColKind:
            return t.kind;
        case ColOrigin:
            return t.origin;
        case ColName:
            return t.name;
        case ColAuthor:
            return t.author;
        case ColTime:
            return t.time;
        case ColParent:
            return QString::number(h.parent);
        case ColInverts:
            return t.inverts > 0 ? QString::number(t.inverts) : QString();
        case ColMerged:
            return h.mergeFrom > 0 ? QString::number(h.mergeFrom) : QString();
        case ColBranch: {
            auto b = _branches.find(h.branch);
            return b != _branches.end() ? b->second : QString();
        }
        default:
            return {};
    }
}

bool TransactionListModel::matches(const App::LogRowHead& h, const Texts& t,
                                   const QString& script) const
{
    // as the list matched its items: every column's text, then the script
    for (int c = 0; c < ColCount; ++c) {
        if (columnText(h, t, c).contains(_scan.running ? _scan.text : _filters.text,
                                         Qt::CaseInsensitive)) {
            return true;
        }
    }
    return script.contains(_scan.running ? _scan.text : _filters.text, Qt::CaseInsensitive);
}

int TransactionListModel::rowCount(const QModelIndex& parent) const
{
    return parent.isValid() ? 0 : static_cast<int>(_order.size());
}

int TransactionListModel::columnCount(const QModelIndex& parent) const
{
    return parent.isValid() ? 0 : ColCount;
}

QVariant TransactionListModel::data(const QModelIndex& index, int role) const
{
    if (!index.isValid() || index.row() >= static_cast<int>(_order.size())) {
        return {};
    }
    const int64_t seq = _order[index.row()];
    const std::size_t i = indexOf(seq);
    if (i >= _heads.size()) {
        return {};
    }
    const App::LogRowHead& h = _heads[i];
    const int column = index.column();
    switch (role) {
        case Qt::DisplayRole: {
            if (column == ColGraph) {
                return {};
            }
            if (column == ColSeq || column == ColParent || column == ColMerged
                || column == ColBranch) {
                return columnText(h, Texts(), column);
            }
            const Texts* t = texts(i);
            return t ? columnText(h, *t, column) : QString();
        }
        case Qt::ToolTipRole:
            if (column == ColAuthor) {
                const Texts* t = texts(i);
                return t ? t->authorTip : QString();
            }
            if (column == ColName) {
                const QString s = script(seq);
                return s.isEmpty() ? QVariant() : QVariant(s);
            }
            return {};
        case Qt::ForegroundRole:
            // a record changed nothing (sec 11): greyed
            if (h.record && _recordColour.isValid()) {
                return _recordColour;
            }
            return {};
        case Qt::TextAlignmentRole:
            if (column == ColSeq || column == ColParent) {
                return QVariant::fromValue(Qt::Alignment(Qt::AlignRight | Qt::AlignVCenter));
            }
            if (column == ColMerged && h.mergeFrom > 0) {
                return QVariant::fromValue(Qt::Alignment(Qt::AlignRight | Qt::AlignVCenter));
            }
            if (column == ColInverts) {
                const Texts* t = texts(i);
                if (t && t->inverts > 0) {
                    return QVariant::fromValue(Qt::Alignment(Qt::AlignRight | Qt::AlignVCenter));
                }
            }
            return {};
        default:
            break;
    }
    if (role == RoleSeq && column == ColSeq) {
        return QVariant::fromValue(static_cast<qlonglong>(h.seq));
    }
    if (role == RoleScript && column == ColName) {
        return script(seq);
    }
    if (role == RoleParent && column == ColParent) {
        return QVariant::fromValue(static_cast<qlonglong>(h.parent));
    }
    if (role == RoleBranch && column == ColBranch) {
        return QVariant::fromValue(static_cast<qlonglong>(h.branch));
    }
    if (role == RoleRecord && column == ColKind) {
        return h.record;
    }
    if (role == RoleMerged && column == ColMerged) {
        return QVariant::fromValue(static_cast<qlonglong>(h.mergeFrom));
    }
    return {};
}

QVariant TransactionListModel::headerData(int section, Qt::Orientation orientation,
                                          int role) const
{
    if (orientation != Qt::Horizontal || role != Qt::DisplayRole) {
        return QAbstractTableModel::headerData(section, orientation, role);
    }
    switch (section) {
        case ColGraph:
            return tr("Graph");
        case ColSeq:
            return tr("Seq");
        case ColKind:
            return tr("Kind");
        case ColOrigin:
            return tr("Origin");
        case ColName:
            return tr("Name");
        case ColAuthor:
            return tr("Author");
        case ColTime:
            return tr("Time");
        case ColParent:
            return tr("Parent");
        case ColInverts:
            return tr("Inverts");
        case ColMerged:
            return tr("Merged");
        case ColBranch:
            return tr("Branch");
        default:
            return {};
    }
}

#include "moc_TransactionListModel.cpp"
