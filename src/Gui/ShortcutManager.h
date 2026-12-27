/****************************************************************************
 *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#ifndef GUI_SHORTCUT_MANAGER_H
#define GUI_SHORTCUT_MANAGER_H

#include <map>
#include <string>
#include <unordered_map>

#include <boost/multi_index_container.hpp>
#include <boost/multi_index/hashed_index.hpp>
#include <boost/multi_index/ordered_index.hpp>
#include <boost/multi_index/member.hpp>

#include <QAction>
#include <QKeySequence>
#include <QPointer>
#include <QTimer>

#include <Base/Parameter.h>

namespace Gui {

class Command;
namespace bmi = boost::multi_index;

class GuiExport ShortcutManager : public QObject, public ParameterGrp::ObserverType
{
    Q_OBJECT

public:
    ShortcutManager();
    ~ShortcutManager() override;

    static ShortcutManager *instance();

    /** Shortcuts stored as an old default, moved to the new one. The manager
     * stores a command's shortcut only where it differs from the command's
     * default (setShortcut), so a user who never chose one has nothing
     * stored; but an older version could have written the default out. Once
     * per configuration -- flagged in `shortcuts`' Settings group, so a key
     * chosen afterwards is kept -- such an entry is removed:
     *  - Std_ToggleNavigation stored as "Esc" (its default until F8,
     *    2026-12-09; flag ToggleNavigationMovedToF8).
     */
    static void migrateStoredDefaults(ParameterGrp::handle shortcuts);
    static void destroy();

    void OnChange(Base::Subject<const char*> &, const char *reason) override;

    /// Clear all user defined shortcut
    void resetAll();
    /// Clear the user defined shortcut of a given command
    void reset(const char *cmd);
    /// Set shortcut of a given command
    void setShortcut(const char *cmd, const char *accel);
    /** Get shortcut of a given command
     * @param cmd: command name
     * @param defaultAccel: default shortcut
     */
    QString getShortcut(const char *cmd, const char *defaultAccel = nullptr);

    /** Let the keys the user gave to commands of the program itself work where
     * no menu and no toolbar shows the command: it has its action then, and
     * the main window hears the key for it. To be called once the main window
     * is there; a key given or taken later is seen to as it is.
     * Not for a workbench's command, which is silent outside of what shows it:
     * the same key is often another workbench's too. Any key of a macro is the
     * user's, one in the macro's own entry (Command::getAccel()) too.
     */
    void reachUserShortcuts();
    /// The same for one command, made since or given another key of its own
    void reachUserShortcut(Command *cmd);
    /// The command is about to be deleted: the main window hears its key no more
    void letGoOf(const Command *cmd);

    /// Return actions having a given shortcut in order of decreasing priority
    std::vector<std::pair<QByteArray, QAction*>> getActionsByShortcut(const QKeySequence &shortcut);

    /// Set properties for a given list of actions in order of decreasing priority
    void setPriorities(const std::vector<QByteArray> &actions);

    /** Set the priority of a given command
     * @param cmd: command name
     * @param priority: priority of the command, bigger value means higher priority
     */
    void setPriority(const char *cmd, int priority);

    /// Get the priority of a given command
    int getPriority(const char *cmd);

    /** Set the top priority of a given command
     * Make the given command the top priority of all commands.
     *
     * @param cmd: command name
     */
    void setTopPriority(const char *cmd);

Q_SIGNALS:
    void shortcutChanged(const char *name, const QKeySequence &oldShortcut);
    void actionShortcutChanged(QAction *, const QKeySequence &oldShortcut);
    void priorityChanged(const char *name, int priority);

protected:
    bool eventFilter(QObject *, QEvent *ev) override;
    bool checkShortcut(QObject *o, const QKeySequence &key);
    void onTimer();

private:
    /// Whether the user has a shortcut for the command, also none: by its name, or
    /// by one it had in an older version, the first of the two that is there
    bool storedShortcut(const char *cmd, std::string &accel) const;
    bool storedByOldName(const char *cmd, std::string &accel) const;
    /// Go back to the command's own default
    void storeDefault(const char *cmd, const char *accel);

    ParameterGrp::handle hShortcuts;
    ParameterGrp::handle hPriorities;
    ParameterGrp::handle hSetting;
    bool busy = false;

    struct ActionKey {
        QKeySequence shortcut;
        QByteArray name;
        explicit ActionKey(const QKeySequence &shortcut, const char *name = "")
            : shortcut(shortcut)
            , name(name)
        {}
        bool operator<(const ActionKey &other) const
        {
            if (shortcut > other.shortcut)
                return false;
            if (shortcut < other.shortcut)
                return true;
            return name < other.name;
        }
    };
    struct ActionData {
        ActionKey key;
        intptr_t pointer;
        QPointer<QAction> action;

        explicit ActionData(QAction *action, const char *name = "")
            : key(action->shortcut(), name)
            , pointer(reinterpret_cast<intptr_t>(action))
            , action(action)
        {}
    };
    bmi::multi_index_container<
        ActionData,
        bmi::indexed_by<
            // hashed index on ActionData::Action pointer
            bmi::hashed_unique<bmi::member<ActionData, intptr_t, &ActionData::pointer>>,
            // ordered index on shortcut + name
            bmi::ordered_non_unique<bmi::member<ActionData, ActionKey, &ActionData::key>>
        >
    > actionMap;

    std::unordered_map<std::string, int> priorities;
    int topPriority;

    /// What reachUserShortcut() has given to the main window, by command
    std::map<std::string, QPointer<QAction>> reached;

    struct ActionInfo {
        QPointer<QAction> action;
        int seq_length;
        int priority;

        ActionInfo(QAction *action, int l, int p)
            : action(action)
            , seq_length(l)
            , priority(p)
        {}
    };
    std::vector<ActionInfo> pendingActions;

    QKeySequence pendingSequence;

    QPointer<QWidget> lastFocus;

    QTimer timer;
    int timeout;
};

}

#endif // GUI_SHORTCUT_MANAGER_H
