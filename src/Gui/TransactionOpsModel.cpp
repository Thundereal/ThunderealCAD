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
#include <map>

#include <QCoreApplication>
#include <QFont>

#include <Base/Console.h>
#include <Base/Exception.h>

#include "TransactionOpsModel.h"

FC_LOG_LEVEL_INIT("TransactionLog", true, true)

using namespace Gui;

namespace
{
//! The panel's own translation context: its texts are translated there.
//! Not `tr`: inside the model's members that name is the class's own.
QString panelTr(const char* text)
{
    return QCoreApplication::translate("Gui::DockWnd::TransactionLogView", text);
}

/// "39 properties and 22 view properties", "1 property"
QString propertyCount(int properties, int viewProperties)
{
    QStringList parts;
    if (properties || !viewProperties) {
        parts << (properties == 1 ? panelTr("1 property")
                                  : panelTr("%1 properties").arg(properties));
    }
    if (viewProperties) {
        parts << (viewProperties == 1 ? panelTr("1 view property")
                                      : panelTr("%1 view properties").arg(viewProperties));
    }
    return parts.join(panelTr(" and "));
}

QString changes(const QString& text, int count)
{
    return count == 1 ? panelTr("%1 -- 1 change").arg(text)
                      : panelTr("%1 -- %2 changes").arg(text).arg(count);
}
}  // namespace

TransactionOpsModel::TransactionOpsModel(QObject* parent)
    : QAbstractItemModel(parent)
{}

TransactionOpsModel::~TransactionOpsModel() = default;

void TransactionOpsModel::clear()
{
    setRows(nullptr, {});
}

void TransactionOpsModel::setRows(App::TransactionStore* store,
                                  std::vector<std::pair<int64_t, int64_t>> rows)
{
    beginResetModel();
    _root.children.clear();
    _store = store;
    _opsRead = 0;
    if (_store) {
        // the owners of each row, counted; an owner of several rows one node
        std::map<long, Node*> objects;
        Node* document = nullptr;
        std::vector<std::unique_ptr<Node>> owners;
        int order = 0;
        try {
            for (const auto& [seq, parent] : rows) {
                for (const auto& o : _store->opOwners(seq)) {
                    Node* node = nullptr;
                    if (o.ckind == "doc") {
                        if (!document) {
                            owners.push_back(std::make_unique<Node>());
                            document = owners.back().get();
                            document->ckind = "doc";
                            document->cid = o.cid;
                            document->first = order++;
                        }
                        node = document;
                    }
                    else {
                        auto found = objects.find(o.cid);
                        if (found == objects.end()) {
                            owners.push_back(std::make_unique<Node>());
                            node = owners.back().get();
                            node->ckind = "obj";
                            node->cid = o.cid;
                            node->first = order++;
                            node->firstSeq = seq;
                            objects.emplace(o.cid, node);
                        }
                        else {
                            node = found->second;
                        }
                    }
                    if (node->cname.empty()) {
                        node->cname = o.cname;
                    }
                    if (node->ctype.empty()) {
                        node->ctype = o.ctype;
                    }
                    node->made = node->made || o.creates > 0;
                    node->deleted = node->deleted || o.removes > 0;
                    // the make or the delete itself is the owner's line,
                    // not an op of its own under it
                    const int count = o.ops - o.creates - o.removes;
                    if (o.ckind == "view") {
                        node->viewParts.push_back({seq, parent, count});
                        node->viewTotal += count;
                        node->oneSidedView += o.oneSided;
                    }
                    else {
                        node->parts.push_back({seq, parent, count});
                        node->total += count;
                        node->oneSided += o.oneSided;
                    }
                    node->all = node->total + node->viewTotal;
                }
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction ops: " << e.what());
        }
        // the objects in the order the rows name them, the document last
        std::stable_sort(owners.begin(), owners.end(),
                         [](const std::unique_ptr<Node>& a, const std::unique_ptr<Node>& b) {
                             return (a->ckind == "doc") < (b->ckind == "doc");
                         });
        for (auto& node : owners) {
            node->kind = Node::Owner;
            node->up = &_root;
            node->row = static_cast<int>(_root.children.size());
            _root.children.push_back(std::move(node));
        }
    }
    endResetModel();
}

void TransactionOpsModel::addGroups(Node* node, const QModelIndex& index)
{
    if (node->fetched) {
        return;
    }
    node->fetched = true;
    std::vector<std::unique_ptr<Node>> made;
    auto add = [&](Node::Kind kind, const char* ckind, const std::vector<Part>& parts, int total) {
        if (total <= 0) {
            return;
        }
        auto group = std::make_unique<Node>();
        group->kind = kind;
        group->ckind = ckind;
        group->cid = node->cid;
        group->ctype = node->ctype;
        group->parts = parts;
        group->total = total;
        group->all = total;
        made.push_back(std::move(group));
    };
    add(Node::View, "view", node->viewParts, node->viewTotal);
    add(Node::Own, "obj", node->parts, node->total);
    append(node, index, std::move(made));
}

void TransactionOpsModel::append(Node* node, const QModelIndex& index,
                                 std::vector<std::unique_ptr<Node>> made)
{
    if (made.empty()) {
        return;
    }
    const int first = static_cast<int>(node->children.size());
    beginInsertRows(index, first, first + static_cast<int>(made.size()) - 1);
    for (auto& child : made) {
        child->up = node;
        child->row = static_cast<int>(node->children.size());
        node->children.push_back(std::move(child));
    }
    endInsertRows();
}

void TransactionOpsModel::readPage(Node* node, const QModelIndex& index)
{
    if (!_store || !holdsOps(*node)) {
        return;
    }
    // the ops from where the last page ended
    std::vector<std::unique_ptr<Node>> made;
    node->fetched = true;
    int skip = node->read;
    int want = PageOps;
    try {
        for (const Part& part : node->parts) {
            if (want <= 0) {
                break;
            }
            if (skip >= part.count) {
                skip -= part.count;
                continue;
            }
            const auto ops = _store->containerOps(part.seq, node->ckind, node->cid, skip, want);
            skip = 0;
            for (const auto& op : ops) {
                auto leaf = std::make_unique<Node>();
                leaf->kind = Node::Op;
                leaf->op = op;
                leaf->opParent = part.parent;
                made.push_back(std::move(leaf));
            }
            want -= static_cast<int>(ops.size());
            node->read += static_cast<int>(ops.size());
            _opsRead += static_cast<qint64>(ops.size());
        }
        // every part read and room left: nothing more, whatever was counted
        if (want > 0) {
            node->total = node->read;
        }
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction ops: " << e.what());
    }
    // the "+N more" node goes, and comes back at the end while some are left
    if (!node->children.empty() && node->children.back()->kind == Node::More) {
        const int at = static_cast<int>(node->children.size()) - 1;
        beginRemoveRows(index, at, at);
        node->children.pop_back();
        endRemoveRows();
    }
    if (node->read < node->total) {
        auto more = std::make_unique<Node>();
        more->kind = Node::More;
        made.push_back(std::move(more));
    }
    append(node, index, std::move(made));
}

void TransactionOpsModel::fetchPage(const QModelIndex& parent)
{
    Node* node = nodeOf(parent);
    if (!node) {
        return;
    }
    if (node->kind == Node::More) {
        node = node->up;
    }
    if (node && node != &_root) {
        readPage(node, indexOf(node));
    }
}

int TransactionOpsModel::nodesHeld() const
{
    int count = 0;
    countNodes(_root, count);
    return count;
}

void TransactionOpsModel::countNodes(const Node& node, int& count) const
{
    count += static_cast<int>(node.children.size());
    for (const auto& child : node.children) {
        countNodes(*child, count);
    }
}

TransactionOpsModel::Node* TransactionOpsModel::nodeOf(const QModelIndex& index) const
{
    if (!index.isValid()) {
        return const_cast<Node*>(&_root);
    }
    return static_cast<Node*>(index.internalPointer());
}

QModelIndex TransactionOpsModel::indexOf(Node* node, int column) const
{
    if (!node || node == &_root) {
        return {};
    }
    return createIndex(node->row, column, node);
}

QModelIndex TransactionOpsModel::index(int row, int column, const QModelIndex& parent) const
{
    Node* node = nodeOf(parent);
    if (!node || row < 0 || column < 0 || column >= ColCount
        || row >= static_cast<int>(node->children.size())) {
        return {};
    }
    return createIndex(row, column, node->children[row].get());
}

QModelIndex TransactionOpsModel::parent(const QModelIndex& child) const
{
    if (!child.isValid()) {
        return {};
    }
    Node* node = nodeOf(child);
    return indexOf(node->up);
}

int TransactionOpsModel::rowCount(const QModelIndex& parent) const
{
    if (parent.isValid() && parent.column() != 0) {
        return 0;
    }
    Node* node = nodeOf(parent);
    return node ? static_cast<int>(node->children.size()) : 0;
}

int TransactionOpsModel::columnCount(const QModelIndex&) const
{
    return ColCount;
}

bool TransactionOpsModel::hasChildren(const QModelIndex& parent) const
{
    Node* node = nodeOf(parent);
    if (!node) {
        return false;
    }
    if (node == &_root) {
        return !node->children.empty();
    }
    if (parent.column() != 0) {
        return false;
    }
    return node->kind != Node::Op && node->kind != Node::More && node->all > 0;
}

bool TransactionOpsModel::canFetchMore(const QModelIndex& parent) const
{
    // the first page only: the view asks again on every layout, and the
    // rest is read when its "+N more" node is chosen (fetchPage())
    Node* node = nodeOf(parent);
    return node && node != &_root && node->kind != Node::Op && node->kind != Node::More
        && !node->fetched && node->all > 0;
}

void TransactionOpsModel::fetchMore(const QModelIndex& parent)
{
    if (!canFetchMore(parent)) {
        return;
    }
    Node* node = nodeOf(parent);
    const QModelIndex index = parent.sibling(parent.row(), 0);
    if (holdsOps(*node)) {
        readPage(node, index);
    }
    else {
        addGroups(node, index);
    }
}

Qt::ItemFlags TransactionOpsModel::flags(const QModelIndex& index) const
{
    if (!index.isValid()) {
        return Qt::NoItemFlags;
    }
    return Qt::ItemIsEnabled | Qt::ItemIsSelectable;
}

QString TransactionOpsModel::ownerName(const Node& node) const
{
    if (!_namer.owner) {
        return QString::fromStdString(node.cname);
    }
    if (!node.made && !node.deleted) {
        return _namer.owner(node.cid, node.cname, nullptr);
    }
    // made or deleted: by the label its kept content has
    std::string labelRef;
    if (_store) {
        try {
            App::LogOp op;
            if (_store->findOp(node.firstSeq, "obj", node.cid, "Label", op)) {
                labelRef = op.vbefore.empty() ? op.vafter : op.vbefore;
            }
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction ops: " << e.what());
        }
    }
    return _namer.owner(node.cid, node.cname, &labelRef);
}

QString TransactionOpsModel::ownerLine(const Node& node) const
{
    if (node.labelled) {
        return node.label;
    }
    QString line;
    switch (node.kind) {
        case Node::View:
            line = changes(panelTr("Display (view properties)"), node.all);
            break;
        case Node::Own:
            line = changes(panelTr("Properties"), node.all);
            break;
        case Node::More:
            line = panelTr("+%1 more").arg(node.up ? node.up->total - node.up->read : 0);
            return line;   // changes as pages are read
        default:
            if (node.ckind == "doc") {
                line = changes(panelTr("Document"), node.all);
            }
            else if (node.deleted) {
                line = panelTr("Deleted %1: %2 kept")
                           .arg(ownerName(node), propertyCount(node.oneSided, node.oneSidedView));
            }
            else if (node.made) {
                line = panelTr("Made %1 (%2)")
                           .arg(ownerName(node), propertyCount(node.oneSided, node.oneSidedView));
            }
            else {
                line = changes(ownerName(node), node.all);
            }
            break;
    }
    node.label = line;
    node.labelled = true;
    return line;
}

QVariant TransactionOpsModel::data(const QModelIndex& index, int role) const
{
    if (!index.isValid()) {
        return {};
    }
    const Node& node = *nodeOf(index);
    const int column = index.column();
    if (node.kind != Node::Op) {
        if (column != ColIdx) {
            return {};
        }
        switch (role) {
            case Qt::DisplayRole:
                return ownerLine(node);
            case Qt::FontRole:
                if (node.kind == Node::Owner) {
                    QFont font;
                    font.setBold(true);
                    return font;
                }
                return {};
            case Qt::ToolTipRole:
                if (node.kind == Node::More) {
                    return panelTr("Choose to list the next %1").arg(PageOps);
                }
                return _namer.ownerTip
                    ? QVariant(_namer.ownerTip(node.cid, node.kind == Node::View, node.ctype))
                    : QVariant();
            case RoleOwner:
                if (node.kind == Node::More) {
                    return {};
                }
                return QVariant::fromValue(static_cast<qlonglong>(node.ckind == "doc" ? 0 : node.cid));
            case RoleMore:
                return node.kind == Node::More;
            case RoleSpanned:
                return true;
            case RoleFolded:
                return node.kind == Node::Owner && (node.made || node.deleted);
            case RoleOwnGroup:
                return node.kind == Node::Own;
            default:
                return {};
        }
    }
    const App::LogOp& op = node.op;
    switch (role) {
        case Qt::DisplayRole:
            switch (column) {
                case ColIdx:
                    return QString::number(op.idx);
                case ColOp:
                    return QString::fromStdString(op.op);
                case ColContainer:
                    return _namer.container ? _namer.container(op) : QString();
                case ColProp:
                    return QString::fromStdString(op.prop);
                case ColType:
                    return QString::fromStdString(op.ptype);
                case ColBefore:
                    return _namer.value ? _namer.value(op.vbefore) : QString();
                case ColAfter:
                    if (op.op == "set" && op.vafter.empty()) {
                        // Of a log written before every commit's values were
                        // stored with it (sec 25.4), or for the moment until
                        // the newest row's are
                        return panelTr("not stored");
                    }
                    return _namer.value ? _namer.value(op.vafter) : QString();
                case ColDerived:
                    return _namer.derived ? _namer.derived(op) : QString();
                default:
                    return {};
            }
        case Qt::ToolTipRole:
            if (column == ColContainer) {
                // what it is by: its kind and id, and its type when known
                QString tip = op.ckind == "doc"
                    ? QStringLiteral("doc")
                    : QStringLiteral("%1:%2").arg(QString::fromStdString(op.ckind)).arg(op.cid);
                if (!op.ctype.empty()) {
                    tip += QStringLiteral(", ") + QString::fromStdString(op.ctype);
                }
                return tip;
            }
            if (column == ColProp && !op.meta.empty()) {
                return QString::fromStdString(op.meta);
            }
            return {};
        case Qt::UserRole:
            switch (column) {
                case ColBefore:
                    return QString::fromStdString(op.vbefore);
                case ColAfter:
                    return QString::fromStdString(op.vafter);
                case ColProp:
                    return QString::fromStdString(op.meta);
                case ColContainer:
                    return QVariant::fromValue(
                        static_cast<qlonglong>(op.ckind == "obj" ? op.cid : 0));
                default:
                    return {};
            }
        case RoleOpSeq:
            return QVariant::fromValue(static_cast<qlonglong>(op.txn));
        case RoleOpParent:
            return QVariant::fromValue(static_cast<qlonglong>(node.opParent));
        default:
            return {};
    }
}

QVariant TransactionOpsModel::headerData(int section, Qt::Orientation orientation, int role) const
{
    if (orientation != Qt::Horizontal || role != Qt::DisplayRole) {
        return QAbstractItemModel::headerData(section, orientation, role);
    }
    switch (section) {
        case ColIdx:
            return panelTr("#");
        case ColOp:
            return panelTr("Op");
        case ColContainer:
            return panelTr("Container");
        case ColProp:
            return panelTr("Property");
        case ColType:
            return panelTr("Type");
        case ColBefore:
            return panelTr("Before");
        case ColAfter:
            return panelTr("After");
        case ColDerived:
            return panelTr("Derived");
        default:
            return {};
    }
}
