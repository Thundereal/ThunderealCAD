// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <QKeyEvent>
#include <QMouseEvent>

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
    return event->key() == Qt::Key_Escape;
}

TechDraw::DrawPage* TechDrawHandler::getPage() const
{
    return viewPage ? viewPage->getDrawPage() : nullptr;
}

QWidget* TechDrawHandler::getCursorWidget()
{
    return viewPage ? viewPage->viewport() : nullptr;
}
