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

#include <algorithm>

#include <QEvent>
#include <QHBoxLayout>
#include <QKeySequence>
#include <QLabel>
#include <QPushButton>

#include <App/Document.h>

#include "EscapeEndsEditNotice.h"
#include "Application.h"
#include "Command.h"
#include "Document.h"
#include "MainWindow.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"
#include "ViewProviderDocumentObject.h"

using namespace Gui;

namespace
{
/// Counts the edits started, so that the notice shows once in each
int editSerial = 0;
/// The edit the notice last showed in
int shownSerial = -1;
QPointer<EscapeEndsEditNotice> shown;
bool watching = false;
}  // namespace

void EscapeEndsEditNotice::watchEdits()
{
    if (watching) {
        return;
    }
    watching = true;
    Application::Instance->signalInEdit.connect([](const ViewProviderDocumentObject&) {
        ++editSerial;
    });
    // Gone with the edit it was about: by then the session's viewers have
    // left it (Document::_resetEditSession)
    Application::Instance->signalResetEdit.connect([](const ViewProviderDocumentObject&) {
        if (shown && (!shown->viewer || !shown->viewer->isEditingViewProvider())) {
            shown->close();
        }
    });
}

void EscapeEndsEditNotice::offer(View3DInventorViewer* viewer)
{
    if (!viewer || !viewer->isVisible() || !viewer->isEditingViewProvider()) {
        return;
    }
    if (ViewParams::getEscapeEndsEdit()) {
        return;
    }
    const long count = ViewParams::getEscapeEndsEditNoticeShown();
    if (count >= MaxShows) {
        return;
    }
    watchEdits();
    if (shownSerial == editSerial) {
        return;
    }
    shownSerial = editSerial;
    ViewParams::setEscapeEndsEditNoticeShown(count + 1);
    if (shown) {
        shown->close();
    }
    shown = new EscapeEndsEditNotice(viewer);
    shown->show();
    shown->raise();
}

void EscapeEndsEditNotice::offerInActiveView(const char* docName)
{
    auto view = qobject_cast<View3DInventor*>(getMainWindow()->activeWindow());
    if (!view || !view->getGuiDocument()) {
        return;
    }
    // The dialog's edit is that view's, not one another document runs
    if (docName && docName[0]
        && std::string(view->getGuiDocument()->getDocument()->getName()) != docName) {
        return;
    }
    offer(view->getViewer());
}

EscapeEndsEditNotice::EscapeEndsEditNotice(View3DInventorViewer* viewer)
    : QFrame(viewer)
    , viewer(viewer)
{
    setObjectName(QStringLiteral("EscapeEndsEditNotice"));
    setAttribute(Qt::WA_DeleteOnClose);
    setAttribute(Qt::WA_ShowWithoutActivating);
    setFocusPolicy(Qt::NoFocus);
    setFrameShape(QFrame::StyledPanel);
    setAutoFillBackground(true);
    setBackgroundRole(QPalette::ToolTipBase);
    setForegroundRole(QPalette::ToolTipText);

    // The key as it is now: the user may have bound End edit to another
    QString key;
    if (Command* cmd = Application::Instance->commandManager().getCommandByName("Std_ResetEdit")) {
        key = QKeySequence(cmd->getShortcut()).toString(QKeySequence::NativeText);
    }
    label =
        new QLabel(key.isEmpty() ? tr("Esc no longer ends the edit: use End edit (Edit menu)")
                                 : tr("Esc no longer ends the edit: press %1 (End edit)").arg(key),
                   this);
    label->setObjectName(QStringLiteral("text"));
    label->setWordWrap(true);
    label->setFocusPolicy(Qt::NoFocus);
    label->setForegroundRole(QPalette::ToolTipText);

    auto again = new QPushButton(tr("Let Esc end edits again"), this);
    again->setObjectName(QStringLiteral("letEscEnd"));
    again->setFocusPolicy(Qt::NoFocus);
    auto never = new QPushButton(tr("Do not show again"), this);
    never->setObjectName(QStringLiteral("doNotShowAgain"));
    never->setFocusPolicy(Qt::NoFocus);

    auto layout = new QHBoxLayout(this);
    layout->setContentsMargins(8, 4, 8, 4);
    layout->addWidget(label, 1);
    layout->addWidget(again);
    layout->addWidget(never);

    connect(again, &QPushButton::clicked, this, [this]() {
        ViewParams::setEscapeEndsEdit(true);
        close();
    });
    connect(never, &QPushButton::clicked, this, [this]() {
        ViewParams::setEscapeEndsEditNoticeShown(MaxShows);
        close();
    });

    timer.setSingleShot(true);
    connect(&timer, &QTimer::timeout, this, &QWidget::close);
    timer.start(10000);

    viewer->installEventFilter(this);
    place();
}

bool EscapeEndsEditNotice::eventFilter(QObject* obj, QEvent* ev)
{
    if (obj == viewer && ev->type() == QEvent::Resize) {
        place();
    }
    return false;
}

void EscapeEndsEditNotice::place()
{
    if (!viewer) {
        return;
    }
    // Bottom-centre, clear of the corners, where the navigation cube and
    // the axis cross sit
    const int margin = 12;
    const int reserve = std::min(viewer->width() / 5, 160);
    const int maxWidth = std::max(160, viewer->width() - 2 * reserve);
    setMaximumWidth(maxWidth);
    adjustSize();
    move((viewer->width() - width()) / 2, std::max(0, viewer->height() - height() - margin));
}

#include "moc_EscapeEndsEditNotice.cpp"
