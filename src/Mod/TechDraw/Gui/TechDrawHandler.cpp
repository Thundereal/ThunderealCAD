// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <QAction>
#include <QCoreApplication>
#include <QKeySequence>
#include <QKeyEvent>
#include <QMenu>
#include <QMouseEvent>
#include <QPointer>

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
        if (viewPage) {
            viewPage->showToolMenu(event->pos());
        }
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
    const QKeySequence keys = nextToolModeKeys();
    if (keys.count() != 1) {
        // unbound, or a sequence of keys: none a page tool takes for itself
        return false;
    }
    const Qt::KeyboardModifiers mods = event->modifiers() & ~Qt::KeypadModifier;
    return QKeyCombination(mods, Qt::Key(event->key())) == keys[0];
}

QKeySequence TechDrawHandler::nextToolModeKeys()
{
    // the key as bound now -- the command has no menu or toolbar button,
    // so no action to ask: the shortcut manager keeps every command's
    Gui::Command* cmd =
        Gui::Application::Instance->commandManager().getCommandByName("TechDraw_NextToolMode");
    if (!cmd) {
        return {};
    }
    return QKeySequence(
        Gui::ShortcutManager::instance()->getShortcut(cmd->getName(), cmd->getAccel()));
}

void TechDrawHandler::fillMenu(QMenu* menu, const QPoint& viewportPos)
{
    Q_UNUSED(viewportPos);
    menu->addSeparator();
    addMenuEntry(menu,
                 "ToolExit",
                 QCoreApplication::translate("TechDrawGui::TechDrawHandler", "Exit Tool"),
                 QKeySequence(Qt::Key_Escape),
                 [this]() { quit(); });
}

QAction* TechDrawHandler::addMenuEntry(QMenu* menu,
                                       const char* name,
                                       const QString& text,
                                       const QKeySequence& key,
                                       std::function<void()> run)
{
    // The key is text only: set as the action's shortcut, it would be another
    // taker of a key the page gives to the tool
    QAction* action = menu->addAction(
        key.isEmpty() ? text
                      : text + QLatin1Char('\t') + key.toString(QKeySequence::NativeText));
    action->setObjectName(QString::fromLatin1(name));
    QPointer<QGVPage> page = viewPage;
    QObject::connect(action, &QAction::triggered, action, [this, page, run]() {
        // the page closes the menu with the tool, but the entry may be on its
        // way already
        if (page && page->toolHandler() == this) {
            run();
        }
    });
    return action;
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
