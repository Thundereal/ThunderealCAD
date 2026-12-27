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

#ifndef _PreComp_
#include <QAbstractButton>
#include <QAction>
#include <QApplication>
#include <QKeySequence>
#include <QLineEdit>
#include <QPointer>
#include <algorithm>
#include <optional>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <Base/Console.h>

#include "EditEnd.h"
#include "Action.h"
#include "Application.h"
#include "Command.h"
#include "Control.h"
#include "Document.h"
#include "InputHint.h"
#include "MainWindow.h"
#include "MDIView.h"
#include "Selection.h"
#include "TaskOwner.h"
#include "TaskView/TaskDialog.h"
#include "TaskView/TaskView.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"

FC_LOG_LEVEL_INIT("Gui", true, true)

using namespace Gui;

namespace
{

constexpr const char* KeepCommand = "Std_ResetEdit";
constexpr const char* CancelCommand = "Std_CancelEdit";

/// How often the note after a Cancel by its key is shown, in all
constexpr int CancelNotes = 2;

/// The edit in the main window's active view, and its panel
struct Current
{
    MDIView* view {nullptr};
    /// The view's document, if an edit runs in the view: a 3D view in edit,
    /// or a view an edit runs in of its own, a TechDraw page
    Document* doc {nullptr};
    /// The view's panel; with no edit, one that works as an edit without
    /// being one (TaskView::TaskDialog::setEditLike)
    TaskView::TaskDialog* dialog {nullptr};

    explicit operator bool() const
    {
        return doc || dialog;
    }
};

Current current()
{
    Current cur;
    cur.view = getMainWindow()->activeWindow();
    Document* doc = cur.view ? cur.view->getGuiDocument() : nullptr;
    if (doc) {
        if (auto view3d = Base::freecad_dynamic_cast<View3DInventor>(cur.view)) {
            if (view3d->getViewer()->isEditingViewProvider()) {
                cur.doc = doc;
            }
        }
        else if (doc->editViewProviderIn(cur.view)) {
            cur.doc = doc;
        }
    }
    if (cur.doc) {
        cur.dialog = Control().activeDialog(TaskOwner(cur.view));
    }
    else {
        TaskView::TaskDialog* dlg = Control().activeDialog();
        cur.dialog = dlg && dlg->isEditLike() ? dlg : nullptr;
    }
    return cur;
}

/// The panel's button for it; with no Cancel, its OK
QAbstractButton* buttonFor(TaskView::TaskDialog* dialog, EditEnd::How how)
{
    if (!dialog) {
        return nullptr;
    }
    if (how == EditEnd::How::Cancel) {
        if (auto button = Control().endButton(dialog, false)) {
            return button;
        }
    }
    return Control().endButton(dialog, true);
}

/// A button's text as the user reads it: no mnemonic marker
QString plain(QString text)
{
    return text.remove(QLatin1Char('&'));
}

QKeySequence keyOf(const char* name)
{
    Command* cmd = Application::Instance->commandManager().getCommandByName(name);
    return cmd ? QKeySequence(cmd->getShortcut()) : QKeySequence();
}

void press(QAbstractButton* button)
{
    if (!button->isEnabled()) {
        getMainWindow()->showMessage(
            EditEnd::tr("'%1' is not available in the panel now.").arg(plain(button->text())));
        return;
    }
    // As a click does it: the focus goes to the button, and what is typed in
    // a field and not confirmed yet is taken first
    QPointer<QAbstractButton> guard(button);
    button->setFocus(Qt::ShortcutFocusReason);
    QWidget* typing = QApplication::focusWidget();
    if (typing && typing != button) {
        typing->clearFocus();
    }
    if (guard) {
        guard->click();
    }
}

/// The steps a Redo has, by their ids: another set after a Cancel is what
/// the Cancel took back
std::vector<int> redoIds(App::Document* doc)
{
    std::vector<int> ids;
    for (const auto& step : doc->getAvailableRedoSteps()) {
        ids.push_back(step.id);
    }
    return ids;
}

/// Whether something was typed in the panel of \a button
bool isTypedIn(const QAbstractButton* button)
{
    const QWidget* page = button->window();
    for (const QWidget* w = button->parentWidget(); w; w = w->parentWidget()) {
        if (qobject_cast<const TaskView::TaskPage*>(w)) {
            page = w;
            break;
        }
    }
    const auto fields = page->findChildren<QLineEdit*>();
    return std::any_of(fields.begin(), fields.end(), [](const QLineEdit* field) {
        return field->isVisible() && field->isModified();
    });
}

/// A key that ends an edit without its changes is new (register 1190): said the
/// first times it took some back, or closed a panel that had not given them yet
void noteCancelled(bool redo)
{
    auto group =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    const long shown = group->GetInt("CancelEditNoteShown", 0);
    if (shown >= CancelNotes) {
        return;
    }
    const QString cancel = keyOf(CancelCommand).toString(QKeySequence::NativeText);
    const QString keep = keyOf(KeepCommand).toString(QKeySequence::NativeText);
    if (cancel.isEmpty() || keep.isEmpty()) {
        return;
    }
    group->SetInt("CancelEditNoteShown", shown + 1);
    getMainWindow()->showMessage(
        (redo ? EditEnd::tr("%1 took the changes back. Redo brings them again; %2 keeps them.")
              : EditEnd::tr("%1 closed the panel without its changes; %2 keeps them."))
            .arg(cancel, keep));
}

/// A key as the hints draw it, or nothing where it is no single stroke
std::optional<InputHint::InputSequence> drawn(const QKeySequence& shortcut)
{
    if (shortcut.count() != 1) {
        return std::nullopt;
    }
    std::list<InputHint::UserInput> keys;
    const auto mods = shortcut[0].keyboardModifiers();
    if (mods & Qt::ControlModifier) {
        keys.push_back(InputHint::UserInput::ModifierCtrl);
    }
    if (mods & Qt::AltModifier) {
        keys.push_back(InputHint::UserInput::ModifierAlt);
    }
    if (mods & Qt::ShiftModifier) {
        keys.push_back(InputHint::UserInput::ModifierShift);
    }
    if (mods & Qt::MetaModifier) {
        keys.push_back(InputHint::UserInput::ModifierMeta);
    }
    keys.push_back(static_cast<InputHint::UserInput>(shortcut[0].key()));
    return InputHint::InputSequence(keys);
}

void addHint(std::list<InputHint>& hints, const char* command, const QString& what)
{
    const QKeySequence shortcut = keyOf(command);
    if (shortcut.isEmpty()) {
        return;
    }
    if (auto sequence = drawn(shortcut)) {
        hints.push_back({QStringLiteral("%1 ") + what, {*sequence}});
    }
    else {
        hints.push_back({shortcut.toString(QKeySequence::NativeText) + QLatin1Char(' ') + what, {}});
    }
}

}  // namespace

bool EditEnd::possible()
{
    return bool(current());
}

void EditEnd::run(How how)
{
    const Current cur = current();
    if (!cur) {
        return;
    }
    auto view3d = cur.doc ? Base::freecad_dynamic_cast<View3DInventor>(cur.view) : nullptr;
    // Not under a held mouse button: the edit's dragger may still hold it
    // (the Coin bug ViewProvider's Escape handler keeps away from), so the
    // edit stays and says why, as the plain Escape that ended edits did.
    if (view3d && view3d->getViewer()->isMouseButtonDown()) {
        FC_WARN("Please release all mouse buttons before exiting editing");
        return;
    }
    if (auto button = buttonFor(cur.dialog, how)) {
        const bool cancels = button == Control().endButton(cur.dialog, false);
        App::Document* doc = cur.doc ? cur.doc->getDocument() : nullptr;
        const std::string name = cancels && doc ? doc->getName() : std::string();
        const std::vector<int> before = doc ? redoIds(doc) : std::vector<int>();
        const bool typed = cancels && isTypedIn(button);
        // None with a panel that only works as an edit
        const App::DocumentT inEdit = doc ? App::DocumentT(doc) : App::DocumentT();
        press(button);
        // The selection goes with the edit
        auto still = view3d ? Application::Instance->getDocument(inEdit.getDocument()) : nullptr;
        if (still && !still->getInEdit()) {
            Selection().clearSelection();
        }
        doc = name.empty() ? nullptr : App::GetApplication().getDocument(name.c_str());
        if (doc) {
            const std::vector<int> after = redoIds(doc);
            const bool redo = !after.empty() && after != before;
            if (redo || typed) {
                noteCancelled(redo);
            }
        }
        return;
    }
    // Nothing to press
    if (view3d) {
        Command::doCommand(Command::Gui, "Gui.getDocument('%s').resetEdit()",
                           cur.doc->getDocument()->getName());
        Selection().clearSelection();
    }
    else if (cur.dialog) {
        Control().accept(cur.dialog->owner());
    }
    else {
        cur.doc->resetEditIn(cur.view);
    }
}

bool EditEnd::pressIn(const TaskOwner& owner, How how)
{
    auto button = buttonFor(Control().activeDialog(owner), how);
    if (!button) {
        return false;
    }
    press(button);
    return true;
}

std::list<InputHint> EditEnd::hints()
{
    std::list<InputHint> hints;
    const Current cur = current();
    if (!cur) {
        return hints;
    }
    auto ok = buttonFor(cur.dialog, How::Keep);
    auto cancel = cur.dialog ? Control().endButton(cur.dialog, false) : nullptr;
    if (!cancel) {
        //: Status bar, behind the key that ends the edit in progress
        const QString finish = tr("finish");
        addHint(hints, KeepCommand, finish);
        if (hints.empty()) {
            addHint(hints, CancelCommand, finish);
        }
        return hints;
    }
    //: Status bar, behind the key that ends the edit in progress
    addHint(hints, KeepCommand, ok ? plain(ok->text()) : tr("finish"));
    addHint(hints, CancelCommand, plain(cancel->text()));
    return hints;
}
