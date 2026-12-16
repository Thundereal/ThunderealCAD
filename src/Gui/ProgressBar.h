/***************************************************************************
 *   Copyright (c) 2004 Werner Mayer <wmayer[at]users.sourceforge.net>     *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef GUI_PROGRESSBAR_H
#define GUI_PROGRESSBAR_H

#include <QProgressBar>
#ifdef QT_WINEXTRAS_LIB
#include <QWinTaskbarButton>
#include <QWinTaskbarProgress>
#endif

#include <functional>
#include <string>
#include <vector>

#include <Base/Sequencer.h>


namespace Gui {

/**
 * Progress that is no Base::Sequencer's, shown on the status bar's progress
 * bar and in its hover display beside the sequences: a recompute made by
 * worker processes (docs/WorkerProcess.md sec 104). A source is asked for
 * its rows at each tick of the bar's poll, on the GUI thread; nothing is
 * pushed, no event loop is run, and no sequencer is started for it. Its
 * rows are roots (depth 0) each followed by its own (depth 1...), merged
 * into the snapshot by the snapshot's own rule: while a blocking sequence
 * runs, a source's rows are shown and not counted.
 */
class GuiExport ProgressSources
{
public:
    using Rows = std::vector<Base::SequencerManager::Info>;
    using Source = std::function<void(Rows&)>;
    /// Shown from now, under `key`: the bar polls it until removed or it
    /// gives no rows
    static void set(const std::string& key, Source source);
    /// No more of it: the bar goes at once when nothing else is shown
    static void remove(const std::string& key);
    static bool any();
    /// The sources' rows merged into `snap`
    static void merge(Base::SequencerManager::Snapshot& snap);
};

struct SequencerBarPrivate;
struct ProgressBarPrivate;
class ProgressBar;

/**
 * FreeCAD's progress bar for long operations
 * To see how to use the progress bar have a look at the following examples:
 *
 * \code
 * unsigned long steps = ...
 * Base::SequencerLauncher seq("Starting progress bar", 0);
 *
 * for (unsigned long i=0; i<steps;i++)
 * {
 *   seq.next();
 *   // do one step of your algorithm
 * }
 *
 * \endcode
 *
 * The example below shows how to use two nested progresses.
 *
 * \code
 * void function1()
 * {
 *   unsigned long steps = ...
 *   Base::SequencerLauncger seq("Starting progress bar", 0);
 *
 *   for (unsigned long i=0; i<steps;i++)
 *   {
 *     seq.next();
 *     // do one step of your algorithm
 *   }
 *
 * }
 *
 * void function2()
 * {
 *   unsigned long steps = ...
 *   Base::SequencerLauncher seq("Starting progress bar", 0);
 *
 *   for (unsigned long i=0; i<steps;i++)
 *   {
 *     seq.next();
 *     // do one step of your algorithm calling function1
 *     function1();
 *   }
 * }
 *
 * \endcode
 *
 * If the total number of steps cannot be determined before, use 0 instead of to show
 * just a busy indicator instead of percentage steps.
 * @author Werner Mayer
 */
class GuiExport SequencerBar : public Base::SequencerBase
{
public:
    /** Returns the sequencer object. */
    static SequencerBar* instance();
    /** This restores the last overridden cursor and release the keyboard while the progress bar
    * is running. This is useful e.g. if a modal dialog appears while a long operation is performed
    * to indicate that the user can click on the dialog. Every pause() must eventually be followed
    * by a corresponding @ref resume().
    */
    void pause() override;
    /** This sets the wait cursor again and grabs the keyboard. @see pause() */
    void resume() override;
    bool isBlocking() const override;
    /** True while the aggregate poll timer owns the bar's value/range, so
    * worker-thread ticks don't have to push into the indicator. */
    bool updatesViaPoll() const override;
    /** Returns an instance of the progress bar. It creates one if needed. */
    QProgressBar* getProgressBar(QWidget* parent=nullptr);

    void checkAbort() override;
    /** The Stop command (Std_Stop, 567): the running sequence cancelled,
    * without the question a cancel asks otherwise -- it ends at its next
    * step that may be aborted.
    */
    void requestStop();

protected:
    /** Construction */
    SequencerBar();
    /** Destruction */
    ~SequencerBar() override;

    /** Puts text to the status bar */
    void setText (const char* pszTxt) override;
    /** Starts the progress bar */
    void startStep(bool blocking) override;
    /** Increase the progress bar. */
    void nextStep(bool canAbort) override;
    /** Sets the progress indicator to a certain position. */
    void setProgress(size_t) override;
    /** Sets the total steps of the progress indicator. */
    void setTotalSteps(size_t) override;
    /** Resets the sequencer */
    void resetData() override;
    void showRemainingTime();

private:
    /** @name for internal use only */
    //@{
    void setValue(int step);
    /** Throws an exception to stop the pending operation. */
    void abort();
    /** Performs the UI teardown that resetData() defers: rapid start/stop
    * cycles (per-item indicators) reuse the engaged indicator, and the real
    * teardown runs once nothing has been running for a grace period. With
    * \a force it runs even while launchers are still registered (the
    * emergency unlock path). Main thread only.
    */
    void finishAggregate(bool force = false);
    //@}
    SequencerBarPrivate* d;
    static SequencerBar* _pclSingleton;

    friend class ProgressBar;
};

class ProgressBar : public QProgressBar
{
    Q_OBJECT
    /** Whether the user wants the bar at all. The sequencer decides when it is
    * on screen; the status bar's item registry (MainWindow::addStatusBarItem)
    * finds this property and drives it instead of calling setVisible().
    */
    Q_PROPERTY(bool userEnabled READ isUserEnabled WRITE setUserEnabled)

public:
    /** Construction */
    ProgressBar (SequencerBar* s, QWidget * parent=nullptr);
    /** Destruction */
    ~ProgressBar () override;

    /** Handles all incoming events while the progress bar is running. All key and mouse
    * events are ignored to block user input.
    */
    bool eventFilter(QObject* o, QEvent* e) override;
    /** Shows the live per-sequence detail popup on hover. */
    bool event(QEvent* e) override;
    /** Returns the time in milliseconds that must pass before the progress bar appears.
    */
    int minimumDuration() const;

private Q_SLOTS:
    void resetEx();
    void setRangeEx(int minimum, int maximum);
    void setValueEx(int value);
    /** One tick of the aggregate poll: drives the bar from the consolidated
    * Base::SequencerManager snapshot and stops itself when nothing runs.
    */
    void aggregatePoll();

public Q_SLOTS:
    /** Sets the time that must pass before the progress bar appears to \a ms.
    */
    void setMinimumDuration (int ms);
    /** Starts polling Base::SequencerManager for consolidated progress. */
    void startAggregatePoll();
    /** (Re)arms the grace timer after which the deferred teardown runs. */
    void armAggregateTeardown();

public:
    bool canAbort() const;

    bool isUserEnabled() const;
    void setUserEnabled(bool enabled);
    /** Does not show the bar while the user has it disabled. */
    void setVisible(bool visible) override;

protected:
    void showEvent(QShowEvent*) override;
    void hideEvent(QHideEvent*) override;

protected Q_SLOTS:
    /* Shows the progress bar if it is still hidden after the operation has been started
    * and minimumDuration milliseconds have passed.
    */
    void delayedShow();
    void aboutToShow();
    void aboutToHide();

private:
    /** @name for internal use only */
    //@{
    void resetObserveEventFilter();
    /** Gets the events under control */
    void enterControlEvents(bool);
    /** Loses the control over incoming events*/
    void leaveControlEvents(bool);
    /** Shows/hides the live per-sequence detail popup */
    void showDetailPopup();
    void hideDetailPopup();
    /** The sequences and the progress sources, merged */
    Base::SequencerManager::Snapshot snapshot() const;


    //@}
    ProgressBarPrivate* d;
    SequencerBar* sequencer;

#ifdef QT_WINEXTRAS_LIB
    /* Set up the taskbar progress in windows */
    void setupTaskBarProgress(void);
    QWinTaskbarProgress* m_taskbarProgress;
    QWinTaskbarButton* m_taskbarButton;
#endif
    friend class SequencerBar;
    friend class ProgressSources;
};

} // namespace Gui

#endif // GUI_PROGRESSBAR_H
