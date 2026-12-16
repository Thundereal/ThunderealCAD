// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <QKeySequence>
#include <QKeyEvent>
#include <QMouseEvent>

#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/MainWindow.h>
#include <Gui/ShortcutManager.h>

#include <Mod/TechDraw/App/DrawPage.h>

#include "QGVPage.h"
#include "TechDrawHandler.h"

using namespace TechDrawGui;

bool TechDrawHandler::activate(QGVPage* page)
{
    viewPage = page;
    return page && Gui::ToolHandler::activate();
}

void TechDrawHandler::deactivate()
{
    Gui::ToolHandler::deactivate();
}

void TechDrawHandler::quit()
{
    if (viewPage) {
        viewPage->deactivateHandler();
    }
}

void TechDrawHandler::mousePressEvent(QMouseEvent* event)
{
    Q_UNUSED(event);
}

void TechDrawHandler::mouseReleaseEvent(QMouseEvent* event)
{
    if (event->button() == Qt::RightButton) {
        event->accept();
        quit();
    }
}

void TechDrawHandler::keyPressEvent(QKeyEvent* event)
{
    if (event->key() == Qt::Key_Escape) {
        // ended at the release, as upstream's is
        event->accept();
    }
}

void TechDrawHandler::keyReleaseEvent(QKeyEvent* event)
{
    if (event->key() == Qt::Key_Escape) {
        event->accept();
        quit();
    }
}

bool TechDrawHandler::takesKey(const QKeyEvent* event) const
{
    return event->key() == Qt::Key_Escape
        || (canIterateToolMode() && isNextToolModeKey(event));
}

bool TechDrawHandler::isNextToolModeKey(const QKeyEvent* event)
{
    // the key as bound now -- the command has no menu or toolbar button,
    // so no action to ask: the shortcut manager keeps every command's
    Gui::Command* cmd =
        Gui::Application::Instance->commandManager().getCommandByName("TechDraw_NextToolMode");
    if (!cmd) {
        return false;
    }
    const QKeySequence keys(
        Gui::ShortcutManager::instance()->getShortcut(cmd->getName(), cmd->getAccel()));
    if (keys.count() != 1) {
        // unbound, or a sequence of keys: none a page tool takes for itself
        return false;
    }
    const Qt::KeyboardModifiers mods = event->modifiers() & ~Qt::KeypadModifier;
    return QKeyCombination(mods, Qt::Key(event->key())) == keys[0];
}

TechDraw::DrawPage* TechDrawHandler::getPage() const
{
    return viewPage ? viewPage->getDrawPage() : nullptr;
}

bool TechDrawHandler::isPageActive() const
{
    Gui::MDIView* own = viewPage ? viewPage->ownView() : nullptr;
    return own && Gui::getMainWindow()->activeWindow() == own;
}

QWidget* TechDrawHandler::getCursorWidget()
{
    return viewPage ? viewPage->viewport() : nullptr;
}
