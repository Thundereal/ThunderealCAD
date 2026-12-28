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

#ifndef GUI_TRANSACTIONOPSMODEL_H
#define GUI_TRANSACTIONOPSMODEL_H

#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include <QAbstractItemModel>
#include <QString>

#include <App/TransactionStore.h>
#include <FCGlobal.h>

namespace Gui
{

/** The transaction panel's operations tree, over the document's log store
 * (register 649 item 11; docs/TransactionLogJournal.md).
 * The user: "make the tree view display model based, so mass delete do not
 * explode the display". A widget item per op made tens of thousands of
 * items for a row that deleted a few hundred objects, every one built
 * before the tree showed. This model keeps the rows' owners only -- one
 * node an object, and one for the document -- from one grouped query a
 * row (App::TransactionStore::opOwners), and reads an owner's ops when it
 * is first expanded, a page at a time (PageOps), the rest behind a "+N
 * more" node that reads the next page when chosen (fetchPage()). Under an
 * object are groups only (register 1302; the user: "never insert a group
 * item before any leaf item"): what its view shows it by, then its own
 * properties, each as lazy. The document has no view: its ops are under it.
 * Several rows chosen are one tree: an owner of more than one row is one
 * node, its ops those of each row in seq order.
 * The columns and texts are the panel's own (TransactionLogView); what
 * names an object or says whether a value is kept is the panel's, through
 * Namer.
 */
class GuiExport TransactionOpsModel: public QAbstractItemModel
{
    Q_OBJECT
    // read by the tests through the view (txn-log-ops-scale.py)
    Q_PROPERTY(int nodesHeld READ nodesHeld)
    Q_PROPERTY(qint64 opsRead READ opsRead)

public:
    enum Column
    {
        ColIdx,
        ColOp,
        ColContainer,
        ColProp,
        ColType,
        ColBefore,
        ColAfter,
        ColDerived,
        ColCount
    };
    /// On ColIdx: an owner's node, the object's id (0 for the document);
    /// on an op, the row it is of and that row's parent
    static constexpr int RoleOwner = Qt::UserRole + 40;
    static constexpr int RoleOpSeq = Qt::UserRole + 41;
    static constexpr int RoleOpParent = Qt::UserRole + 42;
    /// On ColIdx: true for a "+N more" node
    static constexpr int RoleMore = Qt::UserRole + 43;
    /// On ColIdx: true for a node spanning the columns (owner, group,
    /// "+N more")
    static constexpr int RoleSpanned = Qt::UserRole + 44;
    /// On ColIdx: true for an owner a row made or deleted, shown closed
    static constexpr int RoleFolded = Qt::UserRole + 45;
    /// On ColIdx: true for the group of an object's own properties, which
    /// opens with its object
    static constexpr int RoleOwnGroup = Qt::UserRole + 46;
    /// The ops an owner's page reads
    static constexpr int PageOps = 200;

    /// How an owner and an op are named: the panel's, over its document
    struct Namer
    {
        /// An object's name: as it is now; where a row made or deleted it
        /// (`labelRef` given, its Label's value or empty), as the log keeps it
        std::function<QString(long cid, const std::string& cname, const std::string* labelRef)>
            owner;
        /// An owner's tooltip: its type
        std::function<QString(long cid, bool view, const std::string& ctype)> ownerTip;
        /// An op's Container cell
        std::function<QString(const App::LogOp& op)> container;
        /// An op's Derived cell
        std::function<QString(const App::LogOp& op)> derived;
        /// The value cells
        std::function<QString(const std::string& ref)> value;
    };

    explicit TransactionOpsModel(QObject* parent = nullptr);
    ~TransactionOpsModel() override;

    void setNamer(Namer namer)
    {
        _namer = std::move(namer);
    }

    /// The tree of rows `rows` -- seq and parent, oldest first -- over
    /// `store`; none clears it. A reset.
    void setRows(App::TransactionStore* store, std::vector<std::pair<int64_t, int64_t>> rows);
    void clear();

    /// The next page of `parent`'s ops, where it has more: what choosing
    /// its "+N more" node does
    void fetchPage(const QModelIndex& parent);

    /// Nodes held now: owners, groups, ops and "+N more" nodes
    int nodesHeld() const;
    /// Ops read from the store since the last setRows()
    qint64 opsRead() const
    {
        return _opsRead;
    }

    QModelIndex index(int row, int column, const QModelIndex& parent = QModelIndex()) const override;
    QModelIndex parent(const QModelIndex& child) const override;
    int rowCount(const QModelIndex& parent = QModelIndex()) const override;
    int columnCount(const QModelIndex& parent = QModelIndex()) const override;
    bool hasChildren(const QModelIndex& parent = QModelIndex()) const override;
    bool canFetchMore(const QModelIndex& parent) const override;
    void fetchMore(const QModelIndex& parent) override;
    QVariant data(const QModelIndex& index, int role = Qt::DisplayRole) const override;
    QVariant headerData(int section, Qt::Orientation orientation,
                        int role = Qt::DisplayRole) const override;
    Qt::ItemFlags flags(const QModelIndex& index) const override;

private:
    struct Node;
    /// An owner's ops of one row, kind "obj", "view" or "doc"
    struct Part
    {
        int64_t seq = 0;
        int64_t parent = 0;
        int count = 0;   // its ops, create and remove left out
    };
    struct Node
    {
        enum Kind
        {
            Owner,
            View,   ///< an object's group of its view provider's ops
            Own,    ///< an object's group of its own ops
            Op,
            More
        } kind = Owner;
        Node* up = nullptr;
        int row = 0;   // its place under `up`
        std::vector<std::unique_ptr<Node>> children;
        // Owner and the groups: what it holds, and how far it is read
        std::string ckind;   // "obj", "doc"; "view" for a View node
        long cid = 0;
        std::string cname;
        std::string ctype;
        std::vector<Part> parts;
        std::vector<Part> viewParts;   // an Owner's view provider's, its View node's
        int total = 0;     // its own ops, an object's those of its Own node
        int viewTotal = 0;
        int all = 0;       // the count its line says: an owner's with its view's
        int oneSided = 0;
        int oneSidedView = 0;
        bool made = false;
        bool deleted = false;
        bool fetched = false;   // its first page read
        int read = 0;           // its ops read
        int first = 0;          // the seq-and-idx order, for the owners
        int64_t firstSeq = 0;
        mutable bool labelled = false;
        mutable QString label;   // made when first shown
        // Op
        App::LogOp op;
        int64_t opParent = 0;
    };

    /// Whether ops stand right under `node`: a group, or the document
    static bool holdsOps(const Node& node)
    {
        return node.kind == Node::View || node.kind == Node::Own
            || (node.kind == Node::Owner && node.ckind == "doc");
    }
    Node* nodeOf(const QModelIndex& index) const;
    QModelIndex indexOf(Node* node, int column = 0) const;
    QString ownerLine(const Node& node) const;
    QString ownerName(const Node& node) const;
    void readPage(Node* node, const QModelIndex& index);
    void addGroups(Node* node, const QModelIndex& index);
    void append(Node* node, const QModelIndex& index, std::vector<std::unique_ptr<Node>> made);
    void countNodes(const Node& node, int& count) const;

    App::TransactionStore* _store = nullptr;
    Namer _namer;
    Node _root;
    qint64 _opsRead = 0;
};

}  // namespace Gui

#endif  // GUI_TRANSACTIONOPSMODEL_H
