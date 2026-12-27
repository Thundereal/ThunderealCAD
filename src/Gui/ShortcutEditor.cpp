/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# include <QAbstractButton>
# include <QAction>
# include <QHeaderView>
# include <QLabel>
# include <QTimer>
# include <QTreeWidget>
#endif

#include "Action.h"
#include "Application.h"
#include "Command.h"
#include "ShortcutEditor.h"
#include "ShortcutManager.h"
#include "Widgets.h"

using namespace Gui;

ShortcutEditor::ShortcutEditor(const Widgets &widgets, QObject *parent)
    : QObject(parent)
    , w(widgets)
{
    connect(w.reset, &QAbstractButton::clicked, this, &ShortcutEditor::onReset);
    if (w.clear)
        connect(w.clear, &QAbstractButton::clicked, this, &ShortcutEditor::onClear);
    if (w.assign) {
        connect(w.assign, &QAbstractButton::clicked, this, &ShortcutEditor::onAssign);
        connect(w.keys, &QLineEdit::textChanged, this, &ShortcutEditor::onKeysChanged);
    }
}

QString ShortcutEditor::keys() const
{
    auto cmd = command();
    return cmd ? ShortcutManager::instance()->getShortcut(cmd->getName(), cmd->getAccel())
               : QString();
}

bool ShortcutEditor::isPending() const
{
    return !name.isEmpty() && QKeySequence(w.keys->text()) != QKeySequence(keys());
}

bool ShortcutEditor::apply()
{
    if (!isPending())
        return false;
    // Text that is no key: a modifier with nothing, a key without a name.
    // None is meant only by an empty field
    const QKeySequence typed(w.keys->text());
    bool known = typed.isEmpty() == w.keys->text().isEmpty();
    for (int i = 0; i < typed.count(); ++i)
        known = known && typed[i].key() != Qt::Key_unknown && typed[i].key() != 0;
    if (!known) {
        w.keys->setText(keys());
        return false;
    }
    set(w.keys->text());
    return true;
}

Command *ShortcutEditor::command() const
{
    if (name.isEmpty())
        return nullptr;
    return Application::Instance->commandManager().getCommandByName(name.constData());
}

void ShortcutEditor::setCommand(const QByteArray &cmdName)
{
    name = cmdName;
    auto cmd = command();
    if (w.place) {
        w.place->setText(cmd ? whereItWorks(cmd) : QString());
        w.place->setVisible(!w.place->text().isEmpty());
    }
    if (!cmd) {
        if (w.assign)
            w.assign->setEnabled(false);
        w.reset->setEnabled(false);
        if (w.current)
            w.current->clear();
        w.keys->clear();
        return;
    }
    const QKeySequence now = ShortcutManager::instance()->getShortcut(cmd->getName(), cmd->getAccel());
    const QKeySequence byDefault = QString::fromUtf8(cmd->getAccel());
    const QKeySequence typed = w.keys->text();
    if (w.current) {
        if (now.isEmpty())
            w.current->clear();
        else
            w.current->setText(now.toString(QKeySequence::NativeText));
    }
    if (w.assign)
        w.assign->setEnabled(!w.keys->text().isEmpty() && now != typed);
    else
        w.keys->setText(now.toString(QKeySequence::NativeText));
    w.reset->setEnabled(now != byDefault);
}

void ShortcutEditor::set(const QString &keys)
{
    if (name.isEmpty())
        return;
    QString native;
    if (!keys.isEmpty())
        native = QKeySequence(keys).toString(QKeySequence::NativeText);
    if (w.current)
        w.current->setText(keys);
    if (w.assign)
        w.keys->clear();
    ShortcutManager::instance()->setShortcut(name, native.toUtf8());

    if (w.assign)
        w.assign->setEnabled(false);
    w.reset->setEnabled(true);
    Q_EMIT done();
}

void ShortcutEditor::onAssign()
{
    set(w.keys->text());
}

void ShortcutEditor::onClear()
{
    set(QString());
}

void ShortcutEditor::onReset()
{
    if (name.isEmpty())
        return;
    ShortcutManager::instance()->reset(name);
    if (w.current)
        w.current->setText(keys());
    if (!w.assign)
        w.keys->setText(keys());
    w.reset->setEnabled(false);
    Q_EMIT done();
}

void ShortcutEditor::onKeysChanged()
{
    if (name.isEmpty())
        return;
    if (!w.keys->isNone()) {
        w.assign->setEnabled(true);
        return;
    }
    auto cmd = command();
    if (cmd && cmd->getAction() && cmd->getAction()->shortcut().isEmpty())
        w.assign->setEnabled(false);  // both key sequences are empty
}

QString ShortcutEditor::whereItWorks(const Command *cmd)
{
    // Its workbench is the one its name begins with: Part_Box, PartWorkbench
    const QString name = QString::fromUtf8(cmd->getName());
    const QString prefix = name.section(QLatin1Char('_'), 0, 0);
    if (prefix.isEmpty() || prefix == name || prefix == QLatin1String("Std"))
        return {};
    const QString wanted = prefix + QStringLiteral("Workbench");
    for (const QString &workbench : Application::Instance->workbenches()) {
        if (workbench.compare(wanted, Qt::CaseInsensitive) == 0)
            return tr("Works while the %1 workbench is active.")
                .arg(Application::Instance->workbenchMenuText(workbench));
    }
    return {};
}

void ShortcutEditor::makeActions(QObject *context)
{
    for (auto cmd : Application::Instance->commandManager().getAllCommands()) {
        if (!cmd->getShortcut().isEmpty())
            cmd->initAction();
    }
    connect(ShortcutManager::instance(), &ShortcutManager::shortcutChanged, context,
        [](const char *cmdName) {
            if (auto cmd = Application::Instance->commandManager().getCommandByName(cmdName))
                cmd->initAction();
        });
}

std::function<void()> ShortcutEditor::initOrderList(QTreeWidget *list,
                                                    QAbstractButton *up,
                                                    QAbstractButton *down,
                                                    std::function<QString()> keys)
{
    QStringList labels;
    labels << tr("Name") << tr("Title");
    list->setHeaderLabels(labels);
    list->header()->hide();
    list->header()->setSectionResizeMode(0, QHeaderView::ResizeToContents);
    list->header()->setSectionResizeMode(1, QHeaderView::ResizeToContents);

    auto move = [list](bool up) {
        auto item = list->currentItem();
        const int index = item ? list->indexOfTopLevelItem(item) : -1;
        const int other = up ? index - 1 : index + 1;
        if (index < 0 || other < 0 || other >= list->topLevelItemCount())
            return;

        std::vector<QByteArray> actions;
        for (int i = 0; i < list->topLevelItemCount(); ++i)
            actions.push_back(list->topLevelItem(i)->data(0, Qt::UserRole).toByteArray());
        std::swap(actions[index], actions[other]);
        ShortcutManager::instance()->setPriorities(actions);
    };
    connect(up, &QAbstractButton::clicked, list, [move]() { move(true); });
    connect(down, &QAbstractButton::clicked, list, [move]() { move(false); });
    connect(list, &QTreeWidget::currentItemChanged, list, [up, down](QTreeWidgetItem *item) {
        up->setEnabled(item != nullptr);
        down->setEnabled(item != nullptr);
    });

    auto timer = new QTimer(list);
    timer->setSingleShot(true);
    connect(timer, &QTimer::timeout, list, [list, keys]() { fillOrderList(list, keys()); });
    auto later = [timer]() { timer->start(200); };
    connect(ShortcutManager::instance(), &ShortcutManager::priorityChanged, timer, later);
    return later;
}

void ShortcutEditor::fillOrderList(QTreeWidget *list, const QString &keys)
{
    QByteArray current;
    if (auto item = list->currentItem())
        current = item->data(0, Qt::UserRole).toByteArray();

    list->clear();
    QTreeWidgetItem *currentItem = nullptr;
    for (const auto &info : ShortcutManager::instance()->getActionsByShortcut(keys)) {
        if (!info.second)
            continue;
        auto item = new QTreeWidgetItem(list);
        item->setText(0, QString::fromUtf8(info.first));
        item->setText(1, Action::cleanTitle(info.second->text()));
        item->setToolTip(0, info.second->toolTip());
        item->setIcon(0, info.second->icon());
        item->setData(0, Qt::UserRole, info.first);
        if (current == info.first)
            currentItem = item;
    }
    list->resizeColumnToContents(0);
    list->resizeColumnToContents(1);
    if (currentItem)
        list->setCurrentItem(currentItem);
}

#include "moc_ShortcutEditor.cpp"
