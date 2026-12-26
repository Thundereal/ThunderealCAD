/***************************************************************************
 *   Copyright (c) 2011 Jürgen Riegel <juergen.riegel@web.de>              *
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


#ifndef GUI_CONTROL_H
#define GUI_CONTROL_H

// Std. configurations

#include <QObject>
#include <bitset>
#include <stack>

#include <fastsignals/signal.h>

#include <Gui/TaskView/TaskDialog.h>

class QDockWidget;
class QTabBar;

namespace App
{
  class DocumentObject;
  class Document;
}

namespace Gui
{
class ViewProvider;
namespace TaskView
{
    class TaskDialog;
    class TaskView;
}


/** The control class
 */
class GuiExport ControlSingleton : public QObject
{
     Q_OBJECT

public:
    static ControlSingleton& instance();
    static void destruct ();

    /** @name dialog handling
     *  These methods are used to control the TaskDialog stuff.
     */
    //@{
    /** Start a task dialog for a view (docs/TaskPanelPerView.md).
     *
     * A task dialog belongs to a view: \a owner, or with none given the
     * view being handled now (TaskOwner::current()). A call that is
     * DEFERRED -- a timer, a queued connection -- must capture
     * TaskOwner::current() when the deferral is made and pass it here,
     * or it names whichever view is active by the time it runs.
     */
    void showDialog(Gui::TaskView::TaskDialog *dlg, const TaskOwner &owner = TaskOwner());
    /** The open dialog, asked for no view in particular.
     *
     * While only one dialog may be open in the process (exclusive()) this
     * is THAT dialog whichever view is active, so that a caller that
     * means "is anything open?" keeps its meaning. When several may be,
     * it is the current view's.
     */
    Gui::TaskView::TaskDialog* activeDialog() const;
    /// The dialog of \a owner's view, or null. A dialog that has no owner
    /// is everybody's.
    Gui::TaskView::TaskDialog* activeDialog(const TaskOwner &owner) const;
    /** The view provider in edit whose dialog \a obj is part of -- a widget
     * of the dialog's content, at any depth -- or null: whose edit an
     * event to it works on (Gui::EditStepScope, docs/HandsOnQueue.md
     * entry 232).
     */
    Gui::ViewProvider* editViewProviderOf(const QObject *obj) const;
    /// The owner of the open dialog \a obj is part of -- a widget of its
    /// content, at any depth -- or nobody
    TaskOwner ownerOfContent(const QObject *obj) const;
    /// Whether any task dialog is open, in any view
    bool hasOpenDialog() const;
    /// The task dialogs shown now, in every view, in the order they were
    /// opened (the panel mirror's, docs/TaskPanelPerView.md sec 6)
    std::vector<Gui::TaskView::TaskDialog*> shownDialogs() const;
    /** Whether showDialog() for \a owner would show a dialog, or refuse.
     *
     * For a caller that has to know before it builds the dialog. Null is
     * the view being handled now, as for showDialog().
     */
    bool mayShowDialog(const TaskOwner &owner = TaskOwner()) const;
    /// The same asked the way upstream keys it
    bool mayShowDialog(App::Document *attachTo) const;
    /** \a owner's view is going, and takes its dialog with it.
     *
     * For a view that is no window of the main window -- a served
     * client's above all -- which nothing else hears of. A window's own
     * closing is heard by the task view (Application::signalCloseView).
     */
    void ownerClosed(const TaskOwner &owner);
    //@}

    /** @name Upstream's signatures
     *  For code ported from there, where a task dialog is keyed by its
     *  document: the dialog of that document's view. Null is the argument
     *  left out.
     */
    //@{
    void showDialog(Gui::TaskView::TaskDialog *dlg, App::Document *attachTo);
    Gui::TaskView::TaskDialog* activeDialog(App::Document *attachedTo) const;
    void accept(App::Document *attachedTo);
    void reject(App::Document *attachedTo);
    void closeDialog(App::Document *attachedTo);
    bool isAllowedAlterDocument(App::Document *attachedTo) const;
    bool isAllowedAlterView(App::Document *attachedTo) const;
    bool isAllowedAlterSelection(App::Document *attachedTo) const;
    //@}

    /** @name task view handling
     */
    //@{
    Gui::TaskView::TaskView* taskPanel() const;
    Gui::TaskView::TaskView* taskWatcherPanel() const;
    /// raising the model view
    void showModelView();
    //@}

    /*!
      If a task dialog is open then it indicates whether this task dialog allows other commands to modify
      the document while it is open. If no task dialog is open true is returned.
     */
    bool isAllowedAlterDocument() const;
    /*!
      If a task dialog is open then it indicates whether this task dialog allows other commands to modify
      the 3d view while it is open. If no task dialog is open true is returned.
     */
    bool isAllowedAlterView() const;
    /*!
      If a task dialog is open then it indicates whether this task dialog allows other commands to modify
      the selection while it is open. If no task dialog is open true is returned.
     */
    bool isAllowedAlterSelection() const;
    /// The same three asked of \a owner's dialog: true when it has none.
    bool isAllowedAlterDocument(const TaskOwner &owner) const;
    bool isAllowedAlterView(const TaskOwner &owner) const;
    bool isAllowedAlterSelection(const TaskOwner &owner) const;

    /// Accept, reject or close the dialog of \a owner's view; nothing
    /// when it has none.
    void accept(const TaskOwner &owner);
    void reject(const TaskOwner &owner);
    void closeDialog(const TaskOwner &owner);
    /// The button of \a dlg that keeps what was done (OK) or takes it back
    /// (Cancel): TaskView::TaskView::endButton()
    QAbstractButton *endButton(const Gui::TaskView::TaskDialog *dlg, bool keep) const;
    /** Close \a dlg once the event handled now is done, after \a msec: that
     * dialog and no other, and nothing if it is closed by then.
     *
     * For what cannot close it at once, being called from it. closeDialog()
     * queued instead names whatever is open by the time it runs: with an
     * edit in each of two documents, the OK of the one took the panel of the
     * other away (register 1123).
     */
    void closeDialogLater(Gui::TaskView::TaskDialog *dlg, int msec = 0);
    /** closeDialogLater() of the dialog of \a vp's edit, for its
     * unsetEdit(): the one of the view the edit runs in, whichever view and
     * whichever document is in front.
     */
    void closeEditDialogLater(const Gui::ViewProvider *vp);

    /// The dialog's page in the task view, its content widgets, its owner.
    fastsignals::signal<void (QWidget *, std::vector<QWidget*> &, const TaskOwner &)> signalShowDialog;
    fastsignals::signal<void (QWidget *, std::vector<QWidget*> &, const TaskOwner &)> signalRemoveDialog;
    /// The page the task view shows changed: to the dialog of this owner,
    /// or to the watchers' page (nobody).
    fastsignals::signal<void (const TaskOwner &)> signalDialogActivated;
    /// Where task panels are shown was switched: in their views, or in
    /// the task view (the preference TaskPanelInView). Sent once the
    /// pages have been moved.
    fastsignals::signal<void ()> signalHostChanged;

public Q_SLOTS:
    /// These three act on the dialog activeDialog() answers, and do nothing
    /// where it answers none. Not to be queued: closeDialogLater()
    void accept();
    void reject();
    void closeDialog();
    /// raises the task view panel
    void showTaskView();

private:
    /// This get called by the TaskView when the Dialog is finished
    void closedDialog(Gui::TaskView::TaskDialog *dlg);

private:
    struct status {
        std::bitset<32> StatusBits;
    } CurrentStatus;

    std::stack<status> StatusStack;

    int oldTabIndex;

private:
    /// Construction
    ControlSingleton();
    /// Destruction
    ~ControlSingleton() override;
    void showDockWidget(QWidget*);
    QTabBar* findTabBar(QDockWidget*) const;
    void aboutToShowDialog(QDockWidget* widget);
    void aboutToHideDialog(QDockWidget* widget);
    /** Whether at most one dialog may be open in the process, but for
     * the dialogs of edits in other documents.
     *
     * The application has one active transaction, and a second dialog
     * opening its own would commit the first one's work in progress
     * (docs/TaskPanelPerView.md sec 8). An edit's transaction is its
     * document's own while the edit runs (App::Application::
     * bindActiveTransaction), so a dialog of another document's edit is
     * let be (blockerOf(); docs/HandsOnQueue.md entry 232). Only
     * dialogOf() and blockerOf() depend on which way this says.
     *
     * A hidden parameter, TaskView/TaskPanelAllowConcurrent, says false
     * instead. It is for tests, which open dialogs that hold no
     * transaction: a dialog per view, the path everything here is built
     * for and nothing yet ships.
     */
    bool exclusive() const;
    /// The dialog an entry point acts on for \a owner; the null owner is
    /// the argument left out.
    Gui::TaskView::TaskDialog* dialogOf(const TaskOwner &owner) const;
    /// The open dialog that keeps one from being shown for \a owner (null
    /// here is nobody), or null. \a incoming is the dialog to be shown,
    /// when it is known (TaskDialog::holdsTransaction()).
    Gui::TaskView::TaskDialog* blockerOf(const TaskOwner &owner,
            const Gui::TaskView::TaskDialog *incoming = nullptr) const;
    /// Whether \a dlg is one of the open dialogs
    bool isOpen(const Gui::TaskView::TaskDialog *dlg) const;
    /// The three entry points with the dialog settled; null is whatever
    /// the task view takes for "the" dialog.
    void acceptDialog(Gui::TaskView::TaskDialog *dlg);
    void rejectDialog(Gui::TaskView::TaskDialog *dlg);
    void removeDialog(Gui::TaskView::TaskDialog *dlg);
    /// showDialog() with the owner settled: null here is nobody.
    void showDialogFor(Gui::TaskView::TaskDialog *dlg, const TaskOwner &owner);
    /// The view a dialog keyed by \a doc belongs to.
    TaskOwner ownerOf(App::Document *doc) const;

    static ControlSingleton* _pcSingleton;
};

/// Get the global instance
inline ControlSingleton& Control()
{
    return ControlSingleton::instance();
}

} //namespace Gui

#endif // GUI_CONTROL_H
