// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_BACKGROUNDSTOP_H
#define GUI_BACKGROUNDSTOP_H

#include <FCGlobal.h>

class QEvent;
class QKeyEvent;
class QObject;
class QWidget;

namespace Gui
{

/** Stopping what computes (register 567).
 *
 * The user, 2026-12-16: "agree ctrl+shift+r is good, ctrl+z cancel and
 * undo, esc no longer cancels". One command, Std_Stop (Edit > Stop, Ctrl+Shift+R
 * by default, Cmd+Shift+R on macOS), and a stop button beside the status
 * bar's progress bar, stop it all, asking nothing:
 *
 *  - a recompute with the worker processes (App::WorkerRecompute::cancel);
 *  - the sequence that holds the GUI thread, a recompute here among them:
 *    it ends at its next step that may be aborted (SequencerBar::requestStop);
 *  - the background jobs, TechDraw's view updates
 *    (Base::SequencerManager::stopBackgroundJobs).
 *
 * A recompute stopped leaves its objects marked for the next one. Whether a
 * recompute may be stopped is the preference Document/CanAbortRecompute. No
 * Esc stops anything any more.
 *
 * While a sequence holds the GUI thread no shortcut reaches a command: the
 * progress bar's input filter takes Stop's key, and Undo's in a recompute
 * (stopThenUndo()), by the shortcuts the commands have now.
 */
class GuiExport BackgroundStop
{
public:
    /// Whether anything Stop stops runs
    static bool canStop();
    /// Stop it all, asking nothing
    static void stop();
    /// Whether a document recomputes here, on this thread
    static bool recomputing();
    /** Ctrl+Z in a recompute here: it is stopped, and the change that
     * started it is undone once the recompute has returned -- one undo,
     * however often the key comes meanwhile
     */
    static void stopThenUndo();
    /// Whether a key is the one of the command Std_Stop now
    static bool isStopKey(const QKeyEvent* event);
    /// Whether a key is the one of the command Std_Undo now
    static bool isUndoKey(const QKeyEvent* event);
    /// The status bar's stop button, made on the first call
    static QWidget* button(QWidget* parent = nullptr);
    /** Show or hide the stop button now, by canStop(): when a sequence
     * takes the GUI thread, which turns the event loop only at its steps
     */
    static void refreshButton();
    /** Whether an input event is for the stop button, to be let through
     * while a sequence holds the input: by its receiver, or -- a mouse event
     * comes to the window first -- by where the pointer is
     */
    static bool isForButton(QObject* receiver, QEvent* event);
};

}  // namespace Gui

#endif  // GUI_BACKGROUNDSTOP_H
