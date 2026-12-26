// SPDX-License-Identifier: LGPL-2.1-or-later

/****************************************************************************
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 ***************************************************************************/

#include "PreCompiled.h"

#include <QAction>
#include <QKeySequence>

#include <App/Document.h>

#include "EscapeEndsEditNotice.h"
#include "Action.h"
#include "Application.h"
#include "Command.h"
#include "Document.h"
#include "MDIView.h"
#include "MainWindow.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"


using namespace Gui;

namespace
{

/// A menu or command text as the user reads it: no mnemonic marker
QString plain(QString text)
{
    return text.remove(QLatin1Char('&'));
}

}  // namespace

QString EscapeEndsEditNotice::text()
{
    // The names the user sees where they are shown: the preferences
    // dialog's own (Gui::Dialog::DlgSettingsNavigation and DlgPreferences,
    // whose .ui files hold them; the group as DlgPreferencesImp translates
    // it), the menu bar's and the command's
    const QString box =
        QCoreApplication::translate("Gui::Dialog::DlgSettingsNavigation", "Escape ends the edit");
    const QString page =
        QCoreApplication::translate("Gui::Dialog::DlgSettingsNavigation", "Navigation");
    const QString group = QCoreApplication::translate("QObject", "Display");
    const QString dialog = QCoreApplication::translate("Gui::Dialog::DlgPreferences", "Preferences");

    QString key;
    QString cancel;
    QString command;
    if (Command* cmd = Application::Instance->commandManager().getCommandByName("Std_CancelEdit")) {
        cancel = QKeySequence(cmd->getShortcut()).toString(QKeySequence::NativeText);
    }
    if (Command* cmd = Application::Instance->commandManager().getCommandByName("Std_ResetEdit")) {
        // the key as it is now: the user may have bound End edit to another
        key = QKeySequence(cmd->getShortcut()).toString(QKeySequence::NativeText);
        if (Action* action = cmd->getAction()) {
            command = plain(action->action()->text());
        }
        else {
            command = plain(QCoreApplication::translate(cmd->className(), cmd->getMenuText()));
        }
    }
    if (!key.isEmpty() && !cancel.isEmpty()) {
        return tr("Esc does not end the edit. Press %1 to keep the changes, %2 to cancel them, or tick '%3' in %4 > %5 > %6.")
            .arg(key, cancel, box, dialog, group, page);
    }
    if (!key.isEmpty()) {
        return tr("Esc does not end the edit. Press %1, or tick '%2' in %3 > %4 > %5.")
            .arg(key, box, dialog, group, page);
    }
    const QString menu = plain(QCoreApplication::translate("Workbench", "&Edit"));
    return tr("Esc does not end the edit. Use %1 > %2, or tick '%3' in %4 > %5 > %6.")
        .arg(menu, command, box, dialog, group, page);
}

void EscapeEndsEditNotice::offer(View3DInventorViewer* viewer)
{
    if (!viewer || !viewer->isEditingViewProvider()) {
        return;
    }
    if (ViewParams::getEscapeEndsEdit()) {
        return;
    }
    // The action message: the same text again only restarts its timer
    getMainWindow()->showMessage(text());
}

void EscapeEndsEditNotice::offerIn(MDIView* view, bool editLike)
{
    if (ViewParams::getEscapeEndsEdit()) {
        return;
    }
    if (!editLike) {
        if (auto view3d = qobject_cast<View3DInventor*>(view)) {
            offer(view3d->getViewer());
            return;
        }
        Document* doc = view ? view->getGuiDocument() : nullptr;
        if (!doc || !doc->editViewProviderIn(view)) {
            return;
        }
    }
    // The action message: the same text again only restarts its timer
    getMainWindow()->showMessage(text());
}

void EscapeEndsEditNotice::offerInActiveView(const char* docName, bool editLike)
{
    MDIView* view = getMainWindow()->activeWindow();
    if (editLike) {
        offerIn(view, true);
        return;
    }
    if (!view || !view->getGuiDocument()) {
        return;
    }
    // The dialog's edit is that view's, not one another document runs
    if (docName && docName[0]
        && std::string(view->getGuiDocument()->getDocument()->getName()) != docName) {
        return;
    }
    offerIn(view);
}
