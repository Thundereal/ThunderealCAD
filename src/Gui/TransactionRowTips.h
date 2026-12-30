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

#ifndef GUI_TRANSACTIONROWTIPS_H
#define GUI_TRANSACTIONROWTIPS_H

#include <cstdint>
#include <functional>
#include <map>
#include <string>

#include <QCoreApplication>
#include <QString>
#include <QStringList>

#include <FCGlobal.h>

namespace App
{
class Document;
class TransactionLog;
class TransactionStore;
struct LogTransaction;
struct LogVersion;
}  // namespace App

namespace Gui
{

class TransactionListModel;

/// What the log keeps, in the words the user knows it by
namespace LogText
{
/** What took a version, as its tooltip's first line says (register 655, the
 * user: "give special name for non-user initiated saves", "include 'user
 * save' as one of the reason"): "Saved by you" for the user's, "Auto saved:
 * ..." for one taken on its own, nothing for one from before the mark.
 */
QString versionCauseText(const App::LogVersion& v);
/** An object of the log as the user knows it (register 649): "Label
 * (Name)" while it is in the document; once it is gone, the internal name a
 * create or remove op carried, else its id, said deleted. \a name gets its
 * internal name, for the filter.
 */
QString logObjectText(App::Document* doc, long cid, const std::string& cname,
                      QString* name = nullptr);
/** A row's View cell from the view kept on it (register 649): the page's or
 * the spreadsheet's label while its object is in the document, said
 * deleted once it is not; "3D view"; "every view" for a step made in none;
 * the kind of tab for one that shows no document ("Start page");
 * nothing where the row did not record it (a record, a row from before).
 */
QString viewLabel(const QString& view, App::Document* doc);
/** An object of a row by the name it had (register 649 item 10): as it is
 * now while it is in the document; once deleted, by the label its kept
 * content in the log has (\a labelRef, its Label's value) and its internal
 * name, with no "(deleted)" -- the line says so.
 */
QString loggedName(App::Document* doc, App::TransactionLog* log, long cid,
                   const std::string& cname, const std::string& labelRef);
}  // namespace LogText

/** The tooltip of a row of a document's log: the step in words -- what it was
 * and where, the objects it made, deleted and changed -- and every field the
 * row has. The transaction panel has it on a row's Name (register 649 item 8,
 * 1301), the undo and redo lists the words on their steps (1385, 1463), which
 * need no panel.
 *
 * Read from the log, over a list model that holds the rows, filtered or not;
 * nothing for a row the model does not have.
 */
class GuiExport TransactionRowTips
{
    // of this name lupdate files the texts tr() is given in its functions
    Q_DECLARE_TR_FUNCTIONS(Gui::TransactionRowTips)

public:
    /// \a doc gives the document at each call, null for none
    TransactionRowTips(std::function<App::Document*()> doc, const TransactionListModel& rows)
        : _doc(std::move(doc))
        , _rows(rows)
    {}

    /// Row `seq`'s tooltip, made the first time it is asked for
    QString text(int64_t seq);
    /// Its first part alone, the step in words, made as `text()` is
    QString words(int64_t seq);
    /** What a record -- a grey row, one that changed nothing -- is, in
     * sentences a user can read (register 960): the Name's and the Kind's
     * tooltip, and what the value pane begins with when it is selected.
     */
    QString record(int64_t seq) const;
    /// The tooltips made so far let go of: the rows or a name changed
    void clear()
    {
        _made.clear();
        _madeWords.clear();
    }

    /// Row \a seq of \a store, its script left out; seq 0 for none
    static App::LogTransaction rowAt(App::TransactionStore& store, int64_t seq);
    /** Whether \a t took back or made again a step as Undo and Redo do: such
     * a row has the name of what it took. An undo of a row chosen in the log
     * is a step of its own, "Undo ...".
     */
    static bool plainInverse(App::TransactionStore& store, const App::LogTransaction& t);
    /** The row a step was made by: \a seq itself, or, for the undo or the
     * redo that took the step last, the row it began with -- a redo is logged
     * as the inverse of the undo, and the next undo as that of the redo. 0
     * where it is in the log no more.
     */
    static int64_t stepRow(App::TransactionStore& store, int64_t seq);

private:
    /// The step in words, a line for what it was and one for each change;
    /// nothing for a row there is not
    QStringList summary(int64_t seq) const;
    /// Every field of the row that has a text, a line each (register 1301)
    QStringList fields(int64_t seq) const;

    std::function<App::Document*()> _doc;
    const TransactionListModel& _rows;
    std::map<int64_t, QString> _made;
    std::map<int64_t, QString> _madeWords;
};

}  // namespace Gui

#endif  // GUI_TRANSACTIONROWTIPS_H
