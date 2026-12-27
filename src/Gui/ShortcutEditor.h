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

#ifndef GUI_SHORTCUT_EDITOR_H
#define GUI_SHORTCUT_EDITOR_H

#include <functional>
#include <QObject>
#include <QString>

#include <FCGlobal.h>

class QAbstractButton;
class QLabel;
class QTreeWidget;

namespace Gui {

class AccelLineEdit;
class Command;

/** Sets the shortcut of one command, with widgets given to it.
 *
 * What Customize > Keyboard does with the command picked there, for whoever
 * shows the widgets for it: that page, and the omni search. The rules are
 * ShortcutManager's: several commands may have the same keys, and the one
 * they were given to last runs first, until the order is changed.
 */
class GuiExport ShortcutEditor : public QObject
{
    Q_OBJECT
public:
    struct Widgets {
        /// Shows the command's keys as they are; read only, may be null
        AccelLineEdit *current = nullptr;
        /** Takes the new keys. With an Assign button it is empty until some
         * are pressed; without one it shows the command's keys, and apply()
         * stores what stands there.
         */
        AccelLineEdit *keys = nullptr;
        QAbstractButton *reset = nullptr;
        QAbstractButton *assign = nullptr;
        QAbstractButton *clear = nullptr;
        /// Says where the keys work, hidden if there is nothing to say; may be null
        QLabel *place = nullptr;
    };

    ShortcutEditor(const Widgets &widgets, QObject *parent);

    /// The command to set the shortcut of; an empty name for none
    void setCommand(const QByteArray &name);
    const QByteArray &commandName() const { return name; }
    /// The command's keys as they are
    QString keys() const;
    /// Whether other keys stand in the field than the command has
    bool isPending() const;
    /** Give the command the keys that stand in the field, none if it is empty.
     * @return Whether that was a change
     */
    bool apply();

    /** Where a workbench's command answers its shortcut, for the user; empty
     * for one of the program's own, which does everywhere, and where the
     * workbench can not be told.
     */
    static QString whereItWorks(const Command *cmd);

    /** Make the action of every command that has a shortcut, and of each that
     * is given one from now on until \a context goes: ShortcutManager knows
     * the keys of actions, so the list below lacked the others.
     */
    static void makeActions(QObject *context);

    /** The list of the commands that have the same keys, the first one of
     * which runs, and the buttons that change the order.
     * @param list: filled with the name and the title of each
     * @param keys: says which keys, asked each time the list is filled
     * @return Fills the list a moment later, however often it is called until
     * then: to be called as the keys change
     */
    static std::function<void()> initOrderList(QTreeWidget *list,
                                               QAbstractButton *up,
                                               QAbstractButton *down,
                                               std::function<QString()> keys);
    /// Fill the list now
    static void fillOrderList(QTreeWidget *list, const QString &keys);

Q_SIGNALS:
    /// Assign, Clear or Reset has been carried out
    void done();

private:
    Command *command() const;
    void set(const QString &keys);
    void onAssign();
    void onClear();
    void onReset();
    void onKeysChanged();

    Widgets w;
    QByteArray name;
};

} // namespace Gui

#endif // GUI_SHORTCUT_EDITOR_H
