/***************************************************************************
 *   Copyright (c) 2004 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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


#include "PreCompiled.h"

#ifndef _PreComp_
#include <QAction>
#include <QHelpEvent>
#include <QKeyEvent>
#include <QList>
#include <QMouseEvent>
#include <QScreen>
#include <QTextDocument>
#include <QToolTip>
#endif

#include <algorithm>
#include <map>

#include <App/Document.h>
#include <App/TransactionLog.h>
#include <App/Transactions.h>
#include <Base/Console.h>
#include <Base/Exception.h>

#include "DlgUndoRedo.h"
#include "Application.h"
#include "Document.h"
#include "MainWindow.h"
#include "MDIView.h"
#include "TransactionListModel.h"
#include "TransactionRowTips.h"
#include "Widgets.h"

FC_LOG_LEVEL_INIT("Gui", true, true)

using namespace Gui;
using namespace Gui::Dialog;

namespace
{
/// How long a hover waits for the log to have written what it has, seconds
constexpr double TipWait = 0.1;
/// The steps an edit's tooltip lists; the rest are counted
constexpr std::size_t TipSteps = 10;
}  // namespace

/* TRANSLATOR Gui::Dialog::UndoRedoDialog */

UndoRedoMenu::UndoRedoMenu(bool redo, QWidget* parent)
  : QMenu(parent)
  , redo(redo)
{
    connect(this, &QMenu::aboutToShow, this, &UndoRedoMenu::onFetchInfo);
    connect(this, &QMenu::aboutToHide, this, &UndoRedoMenu::endTips);
}

UndoRedoMenu::~UndoRedoMenu() = default;

/**
 *  This method fetches the undo / redo information from the
 *  active document and shows it in the undo / redo dialog.
 */
void UndoRedoMenu::onFetchInfo()
{
    // The groups' menus of the last fill: clear() lets go of their actions
    // but not of them, children of this menu, and every drop-down made more
    const QList<QMenu*> groups = findChildren<QMenu*>(Qt::FindDirectChildrenOnly);
    clear(); // Remove first all items
    for (QMenu* group : groups)
        group->deleteLater();
    endTips();
    rows.clear();
    steps.clear();
    names.clear();
    document.reset();

    MDIView* mdi =  getMainWindow()->activeWindow();
    if (!mdi)
        return;
    names = redo ? mdi->redoActions() : mdi->undoActions();
    steps = mdi->undoSteps(redo);
    // A view whose undo is not its document's lists names only
    bool grouped = steps.size() == static_cast<std::size_t>(names.size());
    if (!grouped) {
        for (const auto& name : names)
            addAction(name, this, &UndoRedoMenu::onSelected);
        return;
    }

    // One row a step, or a group of an edit's steps (sec 12.11), in the
    // order the first of each is listed
    if (auto doc = mdi->getGuiDocument())
        document = std::make_unique<App::DocumentWeakPtrT>(doc->getDocument());
    std::map<int64_t, std::size_t> rowOfGroup;
    for (std::size_t i = 0; i < steps.size(); ++i) {
        const int64_t group = steps[i].group;
        if (group) {
            auto it = rowOfGroup.find(group);
            if (it != rowOfGroup.end()) {
                rows[it->second].push_back(i);
                continue;
            }
            rowOfGroup[group] = rows.size();
        }
        rows.push_back({i});
    }
    for (std::size_t r = 0; r < rows.size(); ++r) {
        const auto& members = rows[r];
        if (members.size() == 1) {
            QAction* action = addAction(names[int(members.front())], this,
                                        &UndoRedoMenu::onSelected);
            action->setData(int(r));
            continue;
        }
        // Named by the step the edit began with: the oldest on an undo's
        // list, the first on a redo's
        const std::size_t first = redo ? members.front() : members.back();
        QMenu* sub = addMenu(tr("%1 (%2 steps)").arg(names[int(first)]).arg(members.size()));
        sub->menuAction()->setData(int(r));
        sub->installEventFilter(this);   // its steps' tooltips
        for (std::size_t m : members) {
            QAction* action = sub->addAction(names[int(m)], this, &UndoRedoMenu::onStepSelected);
            action->setData(QVariantList {int(r), steps[m].id});
        }
    }
}

void UndoRedoMenu::endTips()
{
    logTips.reset();
    logRows.reset();
    firstLogRow = 0;
}

bool UndoRedoMenu::event(QEvent* event)
{
    if (event->type() == QEvent::ToolTip) {
        showTip(this, static_cast<QHelpEvent*>(event));
        return true;
    }
    return QMenu::event(event);
}

bool UndoRedoMenu::eventFilter(QObject* watched, QEvent* event)
{
    if (event->type() == QEvent::ToolTip) {
        if (auto menu = qobject_cast<QMenu*>(watched)) {
            showTip(menu, static_cast<QHelpEvent*>(event));
            return true;
        }
    }
    return QMenu::eventFilter(watched, event);
}

/** Beside the menu, and beside an edit's steps where they are open: over the
 * rows it would hide what the user is choosing from.
 */
void UndoRedoMenu::showTip(QMenu* menu, QHelpEvent* event)
{
    QAction* action = menu->actionAt(event->pos());
    const QString text = action ? tipOf(action) : QString();
    if (text.isEmpty()) {
        QToolTip::hideText();
        return;
    }
    const QRect row = menu->actionGeometry(action);
    QRect taken = geometry();
    if (menu != this)
        taken |= menu->geometry();
    else if (action->menu() && action->menu()->isVisible())
        taken |= action->menu()->geometry();
    QTextDocument measure;
    measure.setDefaultFont(QToolTip::font());
    measure.setHtml(text);
    constexpr int margin = 12;
    const int width = int(measure.idealWidth()) + margin;
    int x = taken.right() + 1;
    if (auto at = menu->screen()) {
        const QRect room = at->availableGeometry();
        if (x + width > room.right())
            x = std::max(room.left(), taken.left() - width - margin);
    }
    QToolTip::showText(QPoint(x, menu->mapToGlobal(row.topLeft()).y()), text, menu, row);
}

QString UndoRedoMenu::tipOf(QAction* action)
{
    // A step of an edit
    const QVariantList data = action->data().toList();
    if (data.size() == 2) {
        for (const auto& step : steps) {
            if (step.id == data[1].toInt())
                return stepTip(step);
        }
        return {};
    }
    const int r = rowOf(action);
    if (r < 0 || r >= int(rows.size()))
        return {};   // names only: a view whose undo is its own
    if (rows[r].size() == 1)
        return stepTip(steps[rows[r].front()]);
    QStringList lines {action->text(), QString()};
    for (std::size_t i = 0; i < rows[r].size() && i < TipSteps; ++i)
        lines << TransactionListModel::clipTipLine(names[int(rows[r][i])]);
    if (rows[r].size() > TipSteps)
        lines << tr("and %1 more").arg(rows[r].size() - TipSteps);
    return wrapToolTip(lines.join(QLatin1Char('\n')), true);
}

App::Document* UndoRedoMenu::shownDocument() const
{
    return document && !document->expired() ? **document : nullptr;
}

QString UndoRedoMenu::stepTip(const App::UndoStep& step)
{
    auto doc = shownDocument();
    auto log = doc ? doc->getTransactionLog() : nullptr;
    if (!log || step.logSeq <= 0)
        return {};
    try {
        // Busy with a long step's values: without, and asked again at the
        // next hover
        if (!log->flushWithin(TipWait))
            return {};
        auto& store = log->store();
        const int64_t row = TransactionRowTips::stepRow(store, step.logSeq);
        if (row <= 0)
            return {};
        if (!logRows) {
            logRows = std::make_unique<TransactionListModel>();
            logRows->setNamer({[this](long cid, const std::string& cname, QString* name) {
                                   return LogText::logObjectText(shownDocument(), cid, cname, name);
                               },
                               [this](const QString& view) {
                                   return LogText::viewLabel(view, shownDocument());
                               }});
            logTips = std::make_unique<TransactionRowTips>(
                [this]() { return shownDocument(); }, *logRows);
        }
        if (firstLogRow == 0 || row < firstLogRow) {
            // From this row on: a long log is not read whole for its end
            logRows->setStore(&store);
            logRows->reload(row);
            firstLogRow = row;
        }
        return logTips->text(row);
    }
    catch (const Base::Exception& e) {
        FC_ERR("undo list: " << e.what());
    }
    return {};
}

int UndoRedoMenu::rowOf(QAction* action) const
{
    if (!action)
        return -1;
    bool ok = false;
    int row = action->data().toInt(&ok);
    if (ok)
        return row;
    // a names-only list: its place
    return int(actions().indexOf(action));
}

bool UndoRedoMenu::takeRows(int rows)
{
    for (int i = 0; i < rows; ++i) {
        // A row that did not go -- refused, and the user did not go on past
        // it -- ends the run: the next message would try it again.
        MDIView* mdi = getMainWindow()->activeWindow();
        const auto before = mdi ? (redo ? mdi->redoActions() : mdi->undoActions()).size() : 0;
        Gui::Application::Instance->sendMsgToActiveView(redo ? "Redo" : "Undo");
        mdi = getMainWindow()->activeWindow();
        if (!mdi || (redo ? mdi->redoActions() : mdi->undoActions()).size() >= before)
            return false;
    }
    return true;
}

/** Closes the dialog and undoes (redoes) down to the row picked. */
void UndoRedoMenu::onSelected()
{
    takeRows(rowOf(static_cast<QAction*>(sender())) + 1);
}

/** A step of a group picked: the rows above it, then the group to it. */
void UndoRedoMenu::onStepSelected()
{
    auto action = static_cast<QAction*>(sender());
    const QVariantList data = action->data().toList();
    if (data.size() != 2)
        return;
    if (!takeRows(data[0].toInt()))
        return;
    MDIView* mdi = getMainWindow()->activeWindow();
    Gui::Document* doc = mdi ? mdi->getGuiDocument() : nullptr;
    if (!doc)
        return;
    App::UndoViewScope scope(mdi->undoView());
    doc->undoTo(data[1].toInt(), redo);
    Gui::Application::Instance->updateActions(true);
}

/** A group's row clicked, not only hovered: the whole edit */
void UndoRedoMenu::mouseReleaseEvent(QMouseEvent* event)
{
    QAction* action = actionAt(event->pos());
    if (action && action->menu() && event->button() == Qt::LeftButton) {
        const int row = rowOf(action);
        close();
        takeRows(row + 1);
        return;
    }
    QMenu::mouseReleaseEvent(event);
}

void UndoRedoMenu::keyPressEvent(QKeyEvent* event)
{
    QAction* action = activeAction();
    if (action && action->menu()
            && (event->key() == Qt::Key_Return || event->key() == Qt::Key_Enter)) {
        const int row = rowOf(action);
        close();
        takeRows(row + 1);
        return;
    }
    QMenu::keyPressEvent(event);
}

/* TRANSLATOR Gui::Dialog::UndoDialog */

UndoDialog::UndoDialog( QWidget* parent )
  : UndoRedoMenu(false, parent)
{
}

UndoDialog::~UndoDialog() = default;

/* TRANSLATOR Gui::Dialog::RedoDialog */

RedoDialog::RedoDialog( QWidget* parent )
  : UndoRedoMenu(true, parent)
{
}

RedoDialog::~RedoDialog() = default;

#include "moc_DlgUndoRedo.cpp"
