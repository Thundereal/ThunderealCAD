// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QApplication>
#include <QKeyEvent>
#include <QKeySequence>
#include <QMouseEvent>
#include <QPointer>
#include <QTimer>
#include <QToolButton>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentParams.h>
#include <Base/Sequencer.h>

#include "BackgroundStop.h"
#include "Application.h"
#include "BitmapFactory.h"
#include "Command.h"
#include "ProgressBar.h"
#include "WorkerRecomputeGui.h"

using namespace Gui;

namespace
{

/// A sequence holds the GUI thread: a recompute here, a file read
bool foregroundRunning()
{
    return Base::Sequencer().isRunning() && Base::SequencerManager::blockingCount() > 0;
}

/// The first key of a command's shortcut now, empty if it has none
QKeyCombination shortcutOf(const char* name)
{
    Command* cmd = Application::Instance->commandManager().getCommandByName(name);
    if (!cmd) {
        return {};
    }
    QKeySequence seq(cmd->getShortcut(), QKeySequence::PortableText);
    if (seq.isEmpty()) {
        return {};
    }
    return seq[0];
}

bool isKey(const QKeyEvent* event, const char* name)
{
    if (!event) {
        return false;
    }
    const QKeyCombination want = shortcutOf(name);
    if (want.key() == Qt::Key(0)) {
        return false;
    }
    // the keypad's own modifier is no part of a shortcut
    const Qt::KeyboardModifiers mods = event->modifiers() & ~Qt::KeypadModifier;
    return QKeyCombination(mods, Qt::Key(event->key())) == want;
}

bool& undoQueued()
{
    static bool queued = false;
    return queued;
}

/// The undo Ctrl+Z asked for in a recompute, once it has returned
void undoWhenReturned()
{
    if (BackgroundStop::recomputing() || foregroundRunning()) {
        // coarse, for it asks again and again (register 1230)
        QTimer::singleShot(50, Qt::CoarseTimer, qApp, &undoWhenReturned);
        return;
    }
    undoQueued() = false;
    Application::Instance->commandManager().runCommandByName("Std_Undo");
}

QPointer<QToolButton>& stopButton()
{
    static QPointer<QToolButton> button;
    return button;
}

}  // namespace

bool BackgroundStop::canStop()
{
    if (App::DocumentParams::getCanAbortRecompute() && workerRecomputesToStop()) {
        return true;
    }
    return Base::SequencerManager::backgroundJobsRunning() || foregroundRunning();
}

void BackgroundStop::stop()
{
    // a recompute's, whichever process runs it, as the preference allows;
    // one here ends at its next step that may be aborted, which it does not
    // take with the preference off (Document::recompute)
    if (App::DocumentParams::getCanAbortRecompute()) {
        stopWorkerRecomputes();
    }
    Base::SequencerManager::stopBackgroundJobs();
    if (foregroundRunning()) {
        SequencerBar::instance()->requestStop();
    }
}

bool BackgroundStop::recomputing()
{
    for (auto doc : App::GetApplication().getDocuments()) {
        if (doc->testStatus(App::Document::Recomputing)) {
            return true;
        }
    }
    return false;
}

void BackgroundStop::stopThenUndo()
{
    stop();
    if (undoQueued()) {
        return;
    }
    undoQueued() = true;
    QTimer::singleShot(0, qApp, &undoWhenReturned);
}

bool BackgroundStop::isStopKey(const QKeyEvent* event)
{
    return isKey(event, "Std_Stop");
}

bool BackgroundStop::isUndoKey(const QKeyEvent* event)
{
    return isKey(event, "Std_Undo");
}

QWidget* BackgroundStop::button(QWidget* parent)
{
    auto& button = stopButton();
    if (button) {
        return button;
    }
    button = new QToolButton(parent);
    button->setAutoRaise(true);
    button->setIcon(BitmapFactory().iconFromTheme("process-stop"));
    button->setToolTip(QApplication::translate(
        "Gui::BackgroundStop",
        "Stop what is being computed: a recompute, and views being updated in the background "
        "(Edit > Stop)"));
    button->setVisible(false);
    QObject::connect(button, &QToolButton::clicked, button, [] { BackgroundStop::stop(); });
    // Shown while there is something to stop. The timer also runs inside a
    // recompute here, which turns the event loop at its steps
    auto timer = new QTimer(button);
    timer->setInterval(250);
    QObject::connect(timer, &QTimer::timeout, button, &BackgroundStop::refreshButton);
    timer->start();
    return button;
}

void BackgroundStop::refreshButton()
{
    if (auto b = stopButton().data()) {
        const bool show = canStop();
        if (b->isVisible() != show) {
            b->setVisible(show);
        }
    }
}

bool BackgroundStop::isForButton(QObject* receiver, QEvent* event)
{
    QToolButton* button = stopButton();
    if (!button || !button->isVisible() || !receiver || !event) {
        return false;
    }
    switch (event->type()) {
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonRelease:
        case QEvent::MouseButtonDblClick:
        case QEvent::MouseMove: {
            if (receiver == button) {
                return true;
            }
            // to the window first: by where the pointer is
            auto mouse = static_cast<QMouseEvent*>(event);
            return QApplication::widgetAt(mouse->globalPosition().toPoint()) == button;
        }
        case QEvent::Enter:
        case QEvent::Leave:
        case QEvent::HoverEnter:
        case QEvent::HoverLeave:
        case QEvent::HoverMove:
            return receiver == button;
        default:
            return false;
    }
}
