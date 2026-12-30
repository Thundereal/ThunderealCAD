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

#include <cstring>
#include <set>
#include <vector>

#include <QCoreApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocale>
#include <QObject>
#include <QRegularExpression>

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/TransactionLog.h>
#include <Base/Console.h>
#include <Base/Exception.h>

#include "TransactionListModel.h"
#include "TransactionRowTips.h"
#include "Widgets.h"

FC_LOG_LEVEL_INIT("TransactionLog", true, true)

using namespace Gui;
using namespace Gui::LogText;

namespace
{
// the rows' columns, by the names the panel has for them
constexpr int TxnKind = TransactionListModel::ColKind;
constexpr int TxnOrigin = TransactionListModel::ColOrigin;
constexpr int TxnName = TransactionListModel::ColName;
constexpr int TxnParent = TransactionListModel::ColParent;
constexpr int TxnInverts = TransactionListModel::ColInverts;
constexpr int TxnMerged = TransactionListModel::ColMerged;
constexpr int TxnBranch = TransactionListModel::ColBranch;
constexpr int TxnView = TransactionListModel::ColView;
/// The owners a summary has a line for; the rest are counted
constexpr std::size_t SummaryOwners = 8;

//! the panel's own translation context: its texts are translated there
QString tr(const char* text)
{
    return QCoreApplication::translate("Gui::DockWnd::TransactionLogView", text);
}

/// An object's internal name from an op: a view provider's op names it
/// "?Name.ViewObject"
QString internalName(const std::string& cname)
{
    QString name = QString::fromStdString(cname);
    if (name.startsWith(QLatin1Char('?')) && name.endsWith(QLatin1String(".ViewObject")))
        name = name.mid(1, name.size() - 1 - int(strlen(".ViewObject")));
    return name;
}


/// A property's name as the property editor shows it: "FontSize" -> "Font Size"
QString editorName(const std::string& prop)
{
    QString out;
    const QString name = QString::fromStdString(prop);
    for (int i = 0; i < name.size(); ++i) {
        const QChar c = name[i];
        if (i > 0 && c.isUpper() && (name[i - 1].isLower()
                                     || (i + 1 < name.size() && name[i + 1].isLower()
                                         && name[i - 1].isUpper())))
            out += QLatin1Char(' ');
        out += c;
    }
    return out;
}

/// The value="..." attributes of a stored value's XML, in order
QStringList fragmentValues(const std::string& fragment)
{
    QStringList out;
    const QString text = QString::fromStdString(fragment);
    static const QRegularExpression value(QStringLiteral("\\bvalue=\"([^\"]*)\""));
    auto it = value.globalMatch(text);
    while (it.hasNext())
        out << it.next().captured(1);
    return out;
}

/** A simple value in words (register 649 item 8): a number as the editor
 * would show it, with the unit of its type; true and false as on and off.
 * Empty where the value is not one simple value.
 */
QString simpleValue(const std::string& ptype, const std::string& fragment)
{
    // a colour is a packed number, a material many values: named, not shown
    const QString kind = QString::fromStdString(ptype);
    if (kind.contains(QLatin1String("Color")) || kind.contains(QLatin1String("Material")))
        return {};
    const QStringList values = fragmentValues(fragment);
    if (values.size() != 1)
        return {};
    QString v = values.front();
    if (v == QLatin1String("true"))
        return QObject::tr("on");
    if (v == QLatin1String("false"))
        return QObject::tr("off");
    bool number = false;
    const double d = v.toDouble(&number);
    if (number) {
        v = QLocale().toString(d, 'g', 6);
        const QString type = QString::fromStdString(ptype);
        if (type.contains(QLatin1String("Length")) || type.contains(QLatin1String("Distance")))
            v += QStringLiteral(" mm");
        else if (type.contains(QLatin1String("Angle")))
            v += QStringLiteral(" deg");
    }
    if (v.size() > 24)
        v = v.left(21) + QStringLiteral("...");
    return v;
}
}  // namespace

QString LogText::versionCauseText(const App::LogVersion& v)
{
    const std::string& c = v.cause;
    if (c == "user")
        return QObject::tr("Saved by you");
    if (v.ofCopy())
        return QObject::tr("A copy saved by you");
    if (c == "auto")
        return QObject::tr("Auto saved: every so many steps, or after the autosave interval");
    if (c == "open")
        return QObject::tr("Auto saved: when the file was opened");
    if (c == "workers")
        return QObject::tr("Auto saved: for a recompute in a worker process");
    if (c == "branch")
        return QObject::tr("Auto saved: before switching branch");
    if (c == "merge")
        return QObject::tr("Auto saved: before taking a branch's changes");
    if (v.takenOnItsOwn())
        return QObject::tr("Auto saved");
    return {};
}

QString LogText::logObjectText(App::Document* doc, long cid, const std::string& cname,
                               QString* name)
{
    if (auto obj = doc ? doc->getObjectByID(cid) : nullptr) {
        const QString internal = QString::fromUtf8(obj->getNameInDocument());
        if (name)
            *name = internal;
        const QString label = QString::fromUtf8(obj->Label.getValue());
        return label == internal ? label : QStringLiteral("%1 (%2)").arg(label, internal);
    }
    const QString internal = cname.empty() ? QStringLiteral("#%1").arg(cid) : internalName(cname);
    if (name)
        *name = internal;
    return QObject::tr("%1 (deleted)").arg(internal);
}

QString LogText::viewLabel(const QString& view, App::Document* doc)
{
    QString text;
    if (view == QLatin1String("all")) {
        text = QObject::tr("every view");
    }
    else if (view == QLatin1String("3d")) {
        text = QObject::tr("3D view");
    }
    else if (view == QLatin1String("view")) {
        text = QObject::tr("another view");
    }
    else if (view.startsWith(QLatin1String("view:"))) {
        // a tab of no document, by its kind (MDIView::undoViewId())
        const QString tab = view.mid(5);
        text = tab == QLatin1String("start")    ? QObject::tr("Start page")
             : tab == QLatin1String("editor")   ? QObject::tr("a macro's editor")
             : tab == QLatin1String("web")      ? QObject::tr("a web page")
                                                : QObject::tr("another view");
    }
    else if (!view.isEmpty()) {
        const QString kind = view.section(QLatin1Char(':'), 0, 0);
        const long id = view.section(QLatin1Char(':'), 1).toLong();
        if (auto obj = doc ? doc->getObjectByID(id) : nullptr)
            text = QString::fromUtf8(obj->Label.getValue());
        else if (kind == QLatin1String("page"))
            text = QObject::tr("a deleted page");
        else if (kind == QLatin1String("sheet"))
            text = QObject::tr("a deleted spreadsheet");
        else
            text = QObject::tr("a deleted object's view");
    }
    return text;
}

QString LogText::loggedName(App::Document* doc, App::TransactionLog* log, long cid,
                            const std::string& cname, const std::string& labelRef)
{
    if (doc && doc->getObjectByID(cid))
        return logObjectText(doc, cid, cname);
    const QString name = cname.empty() ? QStringLiteral("#%1").arg(cid) : internalName(cname);
    App::CapturedValue v;
    if (log && !labelRef.empty() && log->readValue(labelRef, v)) {
        const QStringList values = fragmentValues(v.fragment);
        if (!values.isEmpty() && !values.front().isEmpty() && values.front() != name)
            return QStringLiteral("%1 (%2)").arg(values.front(), name);
    }
    return name;
}

App::LogTransaction TransactionRowTips::rowAt(App::TransactionStore& store, int64_t seq)
{
    for (const auto& t : store.transactionsBetween(seq, seq, false))
        return t;
    return App::LogTransaction();
}

bool TransactionRowTips::plainInverse(App::TransactionStore& store, const App::LogTransaction& t)
{
    return t.inverts > 0 && (t.kind == "undo" || t.kind == "redo")
        && rowAt(store, t.inverts).name == t.name;
}

int64_t TransactionRowTips::stepRow(App::TransactionStore& store, int64_t seq)
{
    App::LogTransaction step = rowAt(store, seq);
    for (int guard = 0; guard < 10000; ++guard) {
        if (step.inverts <= 0 || (step.kind != "undo" && step.kind != "redo"))
            break;
        const App::LogTransaction of = rowAt(store, step.inverts);
        // What it took is trimmed away: nothing is left that tells of the
        // step, but where the row is one, an undo of a row chosen in the log
        if (of.seq == 0)
            return step.name.rfind("Undo ", 0) == 0 ? step.seq : 0;
        if (of.name != step.name)
            break;
        step = of;
    }
    return step.seq;
}

QStringList TransactionRowTips::fields(int64_t seq) const
{
    // The user: "let's put all the column info in the 'Name' tooltip so user
    // can glance it without needing to scroll"
    QStringList lines;
    auto add = [&](int column, const QString& text) {
        if (!text.isEmpty())
            lines << QStringLiteral("%1: %2").arg(
                _rows.headerData(column, Qt::Horizontal, Qt::DisplayRole).toString(), text);
    };
    // another row, with its name: a number alone says little
    auto row = [&](int column) {
        const int64_t of = _rows.cellText(seq, column).toLongLong();
        if (of <= 0)
            return;
        const QString name = _rows.rowName(of);
        add(column, name.isEmpty() ? QString::number(of)
                                   : QStringLiteral("%1 ('%2')").arg(of).arg(name));
    };
    // in the order the panel lists its columns
    for (int column : {TransactionListModel::ColObjects, TransactionListModel::ColTime,
                       TransactionListModel::ColKind, TransactionListModel::ColView,
                       TransactionListModel::ColAuthor, TransactionListModel::ColSeq,
                       TransactionListModel::ColBranch})
        add(column, _rows.cellText(seq, column));
    row(TxnParent);
    row(TxnInverts);
    row(TxnMerged);
    add(TxnOrigin, _rows.cellText(seq, TxnOrigin));
    for (QString& line : lines)
        line = Gui::TransactionListModel::clipTipLine(line);
    return lines;
}

QString TransactionRowTips::record(int64_t seq) const
{
    auto doc = _doc();
    auto l = doc ? doc->getTransactionLog() : nullptr;
    if (!l)
        return {};
    constexpr int fewNames = 5;
    // the first few, the rest counted
    auto few = [](const QStringList& names) {
        const QString text = QStringList(names.mid(0, fewNames)).join(QStringLiteral(", "));
        return names.size() > fewNames
            ? tr("%1 and %2 more").arg(text).arg(names.size() - fewNames)
            : text;
    };
    const QString kind = _rows.cellText(seq, TxnKind);
    const QString name = _rows.cellText(seq, TxnName);
    const QJsonObject said = QJsonDocument::fromJson(_rows.script(seq).toUtf8()).object();
    // The version a save or a snapshot took, by the moment both carry
    auto version = [&]() {
        App::LogVersion found;
        try {
            for (const auto& t : l->store().transactionsBetween(seq, seq, false)) {
                for (const auto& v : l->store().versions()) {
                    if (v.created == t.time && v.branch == t.branch)
                        found = v;
                }
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction log view: " << e.what());
        }
        return found;
    };
    QStringList lines;
    if (kind == QLatin1String("recompute")) {
        QStringList rebuilt;
        QStringList failed;
        int count = 0;
        int gone = 0;
        int errors = 0;
        const QJsonArray objects = said.value(QLatin1String("objects")).toArray();
        for (const auto& value : objects) {
            const QJsonObject o = value.toObject();
            const long id = static_cast<long>(o.value(QLatin1String("id")).toDouble());
            // One deleted since has no name here: it is counted
            const bool there = doc->getObjectByID(id) != nullptr;
            const QString text = there ? loggedName(doc, l, id, std::string(), std::string())
                                       : tr("an object deleted since");
            if (o.contains(QLatin1String("error"))) {
                if (++errors <= fewNames) {
                    failed << tr("%1 failed: %2")
                                  .arg(text, o.value(QLatin1String("error")).toString());
                }
                continue;
            }
            if (!o.contains(QLatin1String("s")))
                continue;   // looked at, not rebuilt
            ++count;
            if (there)
                rebuilt << text;
            else
                ++gone;
        }
        const double seconds = said.value(QLatin1String("seconds")).toDouble();
        const QString took = seconds < 0.01 ? tr("less than 0.01 s")
                                            : tr("%1 s").arg(seconds, 0, 'f', seconds < 10 ? 2 : 1);
        if (said.isEmpty())
            lines << tr("The document was recomputed.");
        else if (count == 0)
            lines << tr("The document was recomputed: no object was rebuilt.");
        else if (count == 1)
            lines << tr("The document was recomputed: 1 object rebuilt in %1.").arg(took);
        else
            lines << tr("The document was recomputed: %1 objects rebuilt in %2.").arg(count).arg(took);
        if (!rebuilt.isEmpty())
            lines << tr("Rebuilt: %1").arg(few(rebuilt));
        if (gone)
            lines << tr("Deleted since: %1").arg(gone);
        lines << failed;
        if (errors > fewNames)
            lines << tr("%1 more failed").arg(errors - fewNames);
    }
    else if (kind == QLatin1String("workers")) {
        lines << tr("A copy of the document was made for the background worker processes.");
    }
    else if (kind == QLatin1String("save") || kind == QLatin1String("history")) {
        const auto v = version();
        if (v.num && v.ofCopy())
            lines << tr("A copy of the document was saved, as version %1.").arg(v.num);
        else
            lines << (v.num ? tr("The document was saved, as version %1.").arg(v.num)
                            : tr("The document was saved."));
    }
    else if (kind == QLatin1String("snapshot")) {
        const auto v = version();
        lines << (v.num ? tr("A snapshot of the document was stored in the log, as version %1.")
                              .arg(v.num)
                        : tr("A snapshot of the document was stored in the log."));
        const QString cause = v.num ? versionCauseText(v) : QString();
        if (!cause.isEmpty())
            lines << cause;
    }
    else if (kind == QLatin1String("restore")) {
        lines << tr("The document was opened from its file.");
    }
    else if (kind == QLatin1String("recover")) {
        lines << tr("The document was recovered from its log after a crash.");
    }
    else if (kind == QLatin1String("switch")) {
        const QString from = said.value(QLatin1String("from_branch")).toString();
        const QString to = _rows.cellText(seq, TxnBranch);
        lines << (from.isEmpty() ? tr("The document was switched to branch %1.").arg(to)
                                 : tr("The document was switched from branch %1 to branch %2.")
                                       .arg(from, to));
    }
    else if (kind == QLatin1String("branch")) {
        lines << tr("A branch was made here: %1").arg(name);
    }
    else if (kind == QLatin1String("trim")) {
        lines << tr("Older rows or versions were taken out of the log: %1").arg(name);
    }
    else if (kind == QLatin1String("squash")) {
        lines << tr("Several rows were put together into one: %1").arg(name);
    }
    else if (kind == QLatin1String("merge")) {
        lines << tr("Another branch was merged into this one: %1").arg(name);
    }
    else if (kind == QLatin1String("import")) {
        lines << tr("Another copy of the file was brought in: %1").arg(name);
    }
    else if (kind == QLatin1String("set")) {
        lines << tr("The documents linked together were imported or merged as a set: %1").arg(name);
    }
    else if (kind == QLatin1String("request")) {
        lines << tr("A file with changes was sent to be merged: %1").arg(name);
    }
    else if (kind == QLatin1String("drop")) {
        lines << tr("A file that was sent is no longer kept: %1").arg(name);
    }
    else if (kind == QLatin1String("login")) {
        lines << tr("Someone connected to the shared session: %1").arg(name);
    }
    else {
        // A step that came to nothing
        lines << (kind == name || name.isEmpty() ? kind : QStringLiteral("%1: %2").arg(kind, name));
    }
    lines << tr("This row is a record: it changed nothing in the document, so there is nothing to "
                "undo.");
    return lines.join(QLatin1Char('\n'));
}

QString TransactionRowTips::text(int64_t seq)
{
    auto cached = _made.find(seq);
    if (cached != _made.end())
        return cached->second;
    const QStringList lines = summary(seq);
    if (lines.isEmpty())
        return {};
    return _made[seq] = wrapToolTip(
               (lines + QStringList {QString()} + fields(seq)).join(QLatin1Char('\n')), true);
}

QString TransactionRowTips::words(int64_t seq)
{
    auto cached = _madeWords.find(seq);
    if (cached != _madeWords.end())
        return cached->second;
    const QStringList lines = summary(seq);
    if (lines.isEmpty())
        return {};
    return _madeWords[seq] = wrapToolTip(lines.join(QLatin1Char('\n')), true);
}

QStringList TransactionRowTips::summary(int64_t seq) const
{
    // The step in words (register 649 item 8, the user: "make it use human
    // readable words to describe the operations ... at least tell user which
    // objects/views involved, and what type of operation"): what it was and
    // where, a line for each object it changed -- made, deleted, changed, its
    // display -- and its recompute in one.
    auto doc = _doc();
    auto l = doc ? doc->getTransactionLog() : nullptr;
    const auto* head = _rows.rowHead(seq);
    if (!l || !head)
        return {};
    if (head->record)
        return {record(seq)};
    const QString kind = _rows.cellText(seq, TxnKind);
    QString what;
    if (kind == QLatin1String("user")) {
        what = tr("your step");
    }
    else if (kind == QLatin1String("implicit")) {
        what = tr("a change made without a step of its own");
    }
    else if (kind == QLatin1String("recompute")) {
        what = tr("a recompute");
    }
    else if (kind == QLatin1String("undo") || kind == QLatin1String("redo")) {
        // what it undid or redid, by its name
        QString of;
        const qlonglong inverts = _rows.cellText(seq, TxnInverts).toLongLong();
        // from the store: the row it undid may be filtered out of the list
        try {
            for (const auto& t : inverts ? l->store().transactionsBetween(inverts, inverts, false)
                                         : std::vector<App::LogTransaction>())
                of = QString::fromStdString(t.name);
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction log view: " << e.what());
        }
        // nothing where the name says it: "Undo Pad"
        what = of.isEmpty() ? (kind == QLatin1String("undo") ? tr("an undo") : tr("a redo"))
                            : QString();
    }
    else {
        what = kind;
    }
    const QString view = _rows.cellText(seq, TxnView);
    const QString title = _rows.cellText(seq, TxnName);
    what = what.isEmpty() ? title : QStringLiteral("%1 -- %2").arg(title, what);
    if (view == tr("3D view"))
        what += tr(", in the 3D view");
    else if (!view.isEmpty() && view != tr("every view"))
        what += tr(", in %1").arg(view);
    QStringList lines {what};
    try {
        struct Owner
        {
            bool made {false};
            bool deleted {false};
            std::vector<const App::LogOp*> changes;
            std::vector<const App::LogOp*> display;
            std::string cname;
            std::string labelRef;
        };
        std::map<long, Owner> owners;
        std::vector<long> order;
        std::vector<const App::LogOp*> documentChanges;
        std::set<long> recomputed;
        auto read = [&l](const std::string& ref) {
            App::CapturedValue v;
            return !ref.empty() && l->readValue(ref, v) ? v.fragment : std::string();
        };
        // what an op changed, its values read here: for the few that are shown,
        // not for each of a row of thousands
        auto changed = [&read](const App::LogOp& op) {
            QString change;
            if (op.op == "addprop") {
                change = tr("added %1").arg(editorName(op.prop));
            }
            else if (op.op == "delprop") {
                change = tr("removed %1").arg(editorName(op.prop));
            }
            else if (op.op == "set") {
                const QString name = editorName(op.prop);
                const QString type = QString::fromStdString(op.ptype);
                if (type.contains(QLatin1String("Shape"))) {
                    // a shape is named, not shown
                    change = name;
                }
                else if (type.contains(QLatin1String("LinkList"))) {
                    // the members put in and taken out, by internal name
                    const QStringList before = fragmentValues(read(op.vbefore));
                    const QStringList after = fragmentValues(read(op.vafter));
                    QStringList moved;
                    for (const auto& n : after) {
                        if (!before.contains(n))
                            moved << QStringLiteral("+") + n;
                    }
                    for (const auto& n : before) {
                        if (!after.contains(n))
                            moved << QStringLiteral("-") + n;
                    }
                    change = moved.isEmpty() ? name
                                             : QStringLiteral("%1 (%2)").arg(name, moved.join(
                                                   QStringLiteral(", ")));
                }
                else {
                    const QString b = simpleValue(op.ptype, read(op.vbefore));
                    const QString a = simpleValue(op.ptype, read(op.vafter));
                    change = !a.isEmpty() && !b.isEmpty() ? QStringLiteral("%1 %2 -> %3").arg(name, b, a)
                        : !a.isEmpty() ? QStringLiteral("%1 -> %2").arg(name, a)
                                       : name;
                }
            }
            return change;
        };
        const auto ops = l->store().ops(seq);
        for (const auto& op : ops) {
            if (op.derived) {
                recomputed.insert(op.cid);
                continue;
            }
            const bool change = op.op == "addprop" || op.op == "delprop" || op.op == "set";
            if (op.ckind == "doc") {
                if (change)
                    documentChanges.push_back(&op);
                continue;
            }
            auto found = owners.find(op.cid);
            if (found == owners.end()) {
                order.push_back(op.cid);
                found = owners.emplace(op.cid, Owner()).first;
            }
            Owner& owner = found->second;
            if (owner.cname.empty())
                owner.cname = op.cname;
            if (op.ckind == "obj" && op.prop == "Label")
                owner.labelRef = op.vbefore.empty() ? op.vafter : op.vbefore;
            if (op.op == "create")
                owner.made = true;
            else if (op.op == "remove")
                owner.deleted = true;
            else if (change)
                (op.ckind == "view" ? owner.display : owner.changes).push_back(&op);
        }
        // a list in the tip: its first names, the rest counted (register 649
        // item 12: a row of hundreds of objects ran past the screen)
        auto listed = [](const auto& items, auto&& nameOf) {
            constexpr std::size_t limit = TransactionListModel::TipNames;
            QStringList shown;
            for (std::size_t i = 0; i < items.size() && i < limit; ++i)
                shown << TransactionListModel::clipTipLine(nameOf(items[i]));
            QString text = shown.join(QStringLiteral(", "));
            if (items.size() > limit)
                text = tr("%1 ... and %2 more").arg(text).arg(items.size() - limit);
            return text;
        };
        auto ownerName = [&](long cid) {
            const Owner& owner = owners[cid];
            return loggedName(doc, l, cid, owner.cname, owner.labelRef);
        };
        auto changeOf = [&changed](const App::LogOp* op) { return changed(*op); };
        std::vector<long> made;
        std::vector<long> deleted;
        // the lines, made where they are shown
        std::vector<std::function<QString()>> owned;
        for (long cid : order) {
            const Owner& owner = owners[cid];
            // one made or deleted is its line alone: what it kept of its
            // properties, and of its display, is no change of their own
            // (register 649 item 10)
            if (owner.made)
                made.push_back(cid);
            else if (owner.deleted)
                deleted.push_back(cid);
        }
        // one line for the objects made, one for those deleted, then the rest
        if (!made.empty())
            owned.emplace_back([&]() { return tr("Made %1").arg(listed(made, ownerName)); });
        if (!deleted.empty())
            owned.emplace_back([&]() { return tr("Deleted %1").arg(listed(deleted, ownerName)); });
        for (long cid : order) {
            const Owner& owner = owners[cid];
            if (owner.made || owner.deleted)
                continue;
            if (!owner.changes.empty())
                owned.emplace_back([&, cid]() {
                    return tr("Changed %1: %2")
                        .arg(ownerName(cid), listed(owners[cid].changes, changeOf));
                });
            if (!owner.display.empty())
                owned.emplace_back([&, cid]() {
                    return tr("Display of %1: %2")
                        .arg(ownerName(cid), listed(owners[cid].display, changeOf));
                });
        }
        if (!documentChanges.empty())
            owned.emplace_back([&]() {
                return tr("Changed the document: %1").arg(listed(documentChanges, changeOf));
            });
        for (std::size_t i = 0; i < owned.size() && i < SummaryOwners; ++i)
            lines << owned[i]();
        if (owned.size() > SummaryOwners)
            lines << tr("+%1 more").arg(owned.size() - SummaryOwners);
        if (!recomputed.empty())
            lines << (recomputed.size() == 1
                          ? tr("and the recompute of 1 object")
                          : tr("and the recompute of %1 objects").arg(recomputed.size()));
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction log view: " << e.what());
    }
    return lines;
}
