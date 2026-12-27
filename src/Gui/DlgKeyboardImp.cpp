/***************************************************************************
 *   Copyright (c) 2005 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
#include <fastsignals/signal.h>
#ifndef _PreComp_
# include <QAction>
# include <QHeaderView>
# include <QMessageBox>
# include <QTimer>
#endif

#include <Base/Parameter.h>
#include <Base/Tools.h>
#include <Base/Console.h>

#include "DlgKeyboardImp.h"
#include "ui_DlgKeyboard.h"
#include "Action.h"
#include "Application.h"
#include "BitmapFactory.h"
#include "Command.h"
#include "Window.h"
#include "PrefWidgets.h"
#include "ShortcutEditor.h"
#include "ShortcutManager.h"
#include "CommandCompleter.h"

FC_LOG_LEVEL_INIT("Gui", true, true)

using namespace Gui::Dialog;

namespace Gui { namespace Dialog {
using GroupMap = std::vector< std::pair<QString, QString> >;

struct GroupMap_find {
    const QString& item;
    GroupMap_find(const QString& item) : item(item) {}
    bool operator () (const std::pair<QString, QString>& elem) const
    {
        return elem.first == item;
    }
};
}
}

/* TRANSLATOR Gui::Dialog::DlgCustomKeyboardImp */

/**
 *  Constructs a DlgCustomKeyboardImp which is a child of 'parent', with the
 *  name 'name' and widget flags set to 'f'
 *
 *  The dialog will by default be modeless, unless you set 'modal' to
 *  true to construct a modal dialog.
 */
DlgCustomKeyboardImp::DlgCustomKeyboardImp( QWidget* parent  )
  : CustomizeActionPage(parent)
  , ui(new Ui_DlgCustomKeyboard)
  , widgetStates(new Gui::PrefWidgetStates(this, false))
  , firstShow(true)
{
    ui->setupUi(this);
    setupConnections();

    widgetStates->addSplitter(ui->splitter);

    ShortcutEditor::makeActions(this);
    editor = new ShortcutEditor({ui->accelLineEditShortcut, ui->editShortcut,
                                 ui->buttonReset, ui->buttonAssign, ui->buttonClear,
                                 ui->labelPlace}, this);
    ui->labelPlace->hide();

    conn = initCommandWidgets(ui->commandTreeWidget,
                              nullptr,
                              ui->categoryBox,
                              ui->editCommand,
                              ui->assignedTreeWidget,
                              ui->buttonUp,
                              ui->buttonDown,
                              ui->editShortcut,
                              ui->accelLineEditShortcut);

    ui->shortcutTimeout->initAutoSave();
}

/** Destroys the object and frees any allocated resources */
DlgCustomKeyboardImp::~DlgCustomKeyboardImp() = default;

void DlgCustomKeyboardImp::setupConnections()
{
    connect(ui->categoryBox, qOverload<int>(&QComboBox::activated),
            this, &DlgCustomKeyboardImp::onCategoryBoxActivated);
    connect(ui->commandTreeWidget, &QTreeWidget::currentItemChanged,
            this, &DlgCustomKeyboardImp::onCommandTreeWidgetCurrentItemChanged);
    connect(ui->buttonResetAll, &QPushButton::clicked,
            this, &DlgCustomKeyboardImp::onButtonResetAllClicked);
}

void DlgCustomKeyboardImp::initCommandCompleter(QLineEdit *edit,
                                                QComboBox *combo,
                                                QTreeWidget *commandTreeWidget,
                                                QTreeWidgetItem *separatorItem)
{
    edit->setPlaceholderText(tr("Type to search..."));
    auto completer = new CommandCompleter(edit, edit);

    QObject::connect(completer, &CommandCompleter::commandActivated,
        [=](const QByteArray &name) {
            CommandManager & cCmdMgr = Application::Instance->commandManager();
            Command *cmd = cCmdMgr.getCommandByName(name.constData());
            if (!cmd)
                return;

            QString group = QString::fromUtf8(cmd->getGroupName());
            int index = combo->findData(group);
            if (index < 0)
                return;
            if (index != combo->currentIndex()) {
                QSignalBlocker blocker(combo);
                combo->setCurrentIndex(index);
                populateCommandList(commandTreeWidget, separatorItem, combo);
            }
            for (int i=0 ; i<commandTreeWidget->topLevelItemCount(); ++i) {
                QTreeWidgetItem *item = commandTreeWidget->topLevelItem(i);
                if (item->data(1, Qt::UserRole).toByteArray() == name) {
                    commandTreeWidget->setCurrentItem(item);
                    return;
                }
            }
        });
}

void DlgCustomKeyboardImp::populateCommandList(QTreeWidget *commandTreeWidget,
                                               QTreeWidgetItem *separatorItem,
                                               QComboBox *combo) 
{
    QByteArray current;
    if (auto item = commandTreeWidget->currentItem())
        current = item->data(1, Qt::UserRole).toByteArray();

    if (separatorItem) {
        commandTreeWidget->takeTopLevelItem(commandTreeWidget->indexOfTopLevelItem(separatorItem));
    }
    commandTreeWidget->clear();
    if (separatorItem) {
        commandTreeWidget->addTopLevelItem(separatorItem);
    }

    CommandManager & cCmdMgr = Application::Instance->commandManager();
    auto group = combo->itemData(combo->currentIndex(), Qt::UserRole).toByteArray();
    auto cmds = group == "All" ? cCmdMgr.getAllCommands()
                                : cCmdMgr.getGroupCommands(group.constData());
    QTreeWidgetItem *currentItem = nullptr;
    for (const Command *cmd : cmds) {
        QTreeWidgetItem* item = new QTreeWidgetItem(commandTreeWidget);
        item->setText(1, Action::commandMenuText(cmd));
        item->setToolTip(1, Action::commandToolTip(cmd));
        item->setData(1, Qt::UserRole, QByteArray(cmd->getName()));
        item->setSizeHint(0, QSize(32, 32));
        if (auto pixmap = cmd->getPixmap())
            item->setIcon(0, BitmapFactory().iconFromTheme(pixmap));
        item->setText(2, cmd->getShortcut());
        if (auto accel = cmd->getAccel())
            item->setText(3, QKeySequence(QString::fromUtf8(accel)).toString());

        if (current == cmd->getName())
            currentItem = item;
    }
    if (currentItem)
        commandTreeWidget->setCurrentItem(currentItem);
    commandTreeWidget->resizeColumnToContents(2);
    commandTreeWidget->resizeColumnToContents(3);
}

fastsignals::connection
DlgCustomKeyboardImp::initCommandList(QTreeWidget *commandTreeWidget,
                                      QTreeWidgetItem *separatorItem,
                                      QComboBox *combo)
{
    QStringList labels;
    labels << tr("Icon") << tr("Command") << tr("Shortcut") << tr("Default");
    commandTreeWidget->setHeaderLabels(labels);
    commandTreeWidget->setIconSize(QSize(32, 32));
    commandTreeWidget->header()->setSectionResizeMode(0, QHeaderView::ResizeToContents);
    commandTreeWidget->header()->setSectionResizeMode(2, QHeaderView::ResizeToContents);
    commandTreeWidget->header()->setSectionResizeMode(3, QHeaderView::ResizeToContents);

    populateCommandGroups(combo);

    // Using a timer to respond to command change for performance, and also
    // because macro command may be added before proper initialization (null
    // menu text, etc.)
    QTimer *timer = new QTimer(combo);
    timer->setSingleShot(true);

    QObject::connect(timer, &QTimer::timeout, [=](){
        populateCommandGroups(combo);
        populateCommandList(commandTreeWidget, separatorItem, combo);
    });

    QObject::connect(ShortcutManager::instance(), &ShortcutManager::shortcutChanged, timer, [timer]() {
        timer->start(100);
    });

    QObject::connect(combo, qOverload<int>(&QComboBox::activated), timer, [timer]() {
        timer->start(100);
    });

    return Application::Instance->commandManager().signalChanged.connect([timer](){
        timer->start(100);
    });
}

fastsignals::connection
DlgCustomKeyboardImp::initCommandWidgets(QTreeWidget *commandTreeWidget,
                                         QTreeWidgetItem *separatorItem,
                                         QComboBox *comboGroups,
                                         QLineEdit *editCommand,
                                         QTreeWidget *priorityList,
                                         QAbstractButton *buttonUp,
                                         QAbstractButton *buttonDown,
                                         Gui::AccelLineEdit *editShortcut,
                                         Gui::AccelLineEdit *currentShortcut)
{
    initCommandCompleter(editCommand, comboGroups, commandTreeWidget, separatorItem);
    auto conn = initCommandList(commandTreeWidget, separatorItem, comboGroups);

    if (priorityList && buttonUp && buttonDown) {
        auto fill = ShortcutEditor::initOrderList(priorityList, buttonUp, buttonDown,
            [editShortcut, currentShortcut]() {
                if (!editShortcut->isNone())
                    return editShortcut->text();
                return currentShortcut ? currentShortcut->text() : QString();
            });
        if (currentShortcut)
            QObject::connect(currentShortcut, &QLineEdit::textChanged, priorityList, fill);
        QObject::connect(editShortcut, &QLineEdit::textChanged, priorityList, fill);
    }

    return conn;
}

void DlgCustomKeyboardImp::populateCommandGroups(QComboBox *combo)
{
    CommandManager & cCmdMgr = Application::Instance->commandManager();
    std::map<std::string,Command*> sCommands = cCmdMgr.getCommands();

    GroupMap groupMap;
    groupMap.emplace_back(QStringLiteral("File"), QString());
    groupMap.emplace_back(QStringLiteral("Edit"), QString());
    groupMap.emplace_back(QStringLiteral("View"), QString());
    groupMap.emplace_back(QStringLiteral("Standard-View"), QString());
    groupMap.emplace_back(QStringLiteral("Tools"), QString());
    groupMap.emplace_back(QStringLiteral("Window"), QString());
    groupMap.emplace_back(QStringLiteral("Help"), QString());
    groupMap.emplace_back(QStringLiteral("Macros"), qApp->translate("Gui::MacroCommand", "Macros"));

    for (const auto & sCommand : sCommands) {
        QString group = QString::fromUtf8(sCommand.second->getGroupName());
        QString text = sCommand.second->translatedGroupName();
        GroupMap::iterator jt;
        jt = std::find_if(groupMap.begin(), groupMap.end(), GroupMap_find(group));
        if (jt != groupMap.end()) {
            if (jt->second.isEmpty())
                jt->second = text;
        }
        else {
            groupMap.push_back(std::make_pair(group, text));
        }
    }
    groupMap.push_back(std::make_pair(QStringLiteral("All"), tr("All")));

    for (const auto & it : groupMap) {
        if (combo->findData(it.first) < 0) {
            combo->addItem(it.second);
            combo->setItemData(combo->count()-1, QVariant(it.first), Qt::UserRole);
        }
    }
}

void DlgCustomKeyboardImp::showEvent(QShowEvent* e)
{
    Q_UNUSED(e);
    // If we did this already in the constructor we wouldn't get the vertical scrollbar if needed.
    // The problem was noticed with Qt 4.1.4 but may arise with any later version.
    if (firstShow) {
        ui->categoryBox->activated(ui->categoryBox->currentIndex());
        firstShow = false;
    }
}

/** Shows the description for the corresponding command */
void DlgCustomKeyboardImp::onCommandTreeWidgetCurrentItemChanged(QTreeWidgetItem* item)
{
    if (!item)
        return;

    editor->setCommand(item->data(1, Qt::UserRole).toByteArray());
}

/** Shows all commands of this category */
void DlgCustomKeyboardImp::onCategoryBoxActivated(int)
{
    editor->setCommand(QByteArray());
}

/** Resets the accelerator of all commands to the default. */
void DlgCustomKeyboardImp::onButtonResetAllClicked()
{
    ShortcutManager::instance()->resetAll();
    ui->buttonReset->setEnabled(false);
}

void DlgCustomKeyboardImp::onAddMacroAction(const QByteArray&)
{
}

void DlgCustomKeyboardImp::onRemoveMacroAction(const QByteArray&)
{
}

void DlgCustomKeyboardImp::onModifyMacroAction(const QByteArray&)
{
    QVariant data = ui->categoryBox->itemData(ui->categoryBox->currentIndex(), Qt::UserRole);
    QString group = data.toString();
    if (group == QStringLiteral("Macros"))
        ui->categoryBox->activated(ui->categoryBox->currentIndex());
}

void DlgCustomKeyboardImp::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        ui->retranslateUi(this);
        int count = ui->categoryBox->count();

        CommandManager & cCmdMgr = Application::Instance->commandManager();
        for (int i=0; i<count; i++) {
            QVariant data = ui->categoryBox->itemData(i, Qt::UserRole);
            std::vector<Command*> aCmds = cCmdMgr.getGroupCommands(data.toByteArray());
            if (!aCmds.empty()) {
                QString text = aCmds[0]->translatedGroupName();
                ui->categoryBox->setItemText(i, text);
            }
        }
        ui->categoryBox->activated(ui->categoryBox->currentIndex());
    }
    else if (e->type() == QEvent::StyleChange) {
        ui->categoryBox->activated(ui->categoryBox->currentIndex());
    }

    QWidget::changeEvent(e);
}

#include "moc_DlgKeyboardImp.cpp"
