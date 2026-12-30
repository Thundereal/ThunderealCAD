/***************************************************************************
 *   Copyright (c) 2009 Jürgen Riegel <juergen.riegel@web.de>              *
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


#ifndef GUI_TASKVIEW_TASKDIALOG_H
#define GUI_TASKVIEW_TASKDIALOG_H

#include <functional>
#include <optional>
#include <string>
#include <vector>

#include <QDialogButtonBox>
#include <QPointer>
#include <FCGlobal.h>

#include <Gui/TaskOwner.h>


namespace App {

}

namespace App {
class DocumentObject;
class DocumentObjectT;
}

namespace Gui {
class ControlSingleton;
class MDIView;
namespace Fw {
class PanelMirror;
}
namespace TaskView {

class TaskContent;
class TaskDialogAttorney;
class TaskDialogPy;
class TaskView;

/// Father class of content with header and Icon
class GuiExport TaskDialog : public QObject
{
    Q_OBJECT

public:
    enum ButtonPosition {
        North, South
    };

    TaskDialog();
    ~TaskDialog() override;

    void addTaskBox(QWidget*);
    /// As above, but with an icon on the box header. Upstream spells the
    /// icon-less form as a default argument; keeping a separate overload
    /// leaves every existing call site here binding to the same function.
    void addTaskBox(const QPixmap& icon, QWidget*);

    void setButtonPosition(ButtonPosition p)
    { pos = p; }
    ButtonPosition buttonPosition() const
    { return pos; }
    const std::vector<QWidget*> &getDialogContent() const;
    bool canClose() const;
    bool tryClose();

    /// tells the framework which buttons are wished for the dialog
    virtual QDialogButtonBox::StandardButtons getStandardButtons() const
    { return QDialogButtonBox::Ok|QDialogButtonBox::Cancel; }
    virtual void modifyStandardButtons(QDialogButtonBox*)
    {}

    /// Defines whether a task dialog can be rejected by pressing Esc
    void setEscapeButtonEnabled(bool on) {
        escapeButton = on;
    }
    bool isEscapeButtonEnabled() const {
        return escapeButton;
    }
    /// The role of the button Esc presses: rejecting by default
    QDialogButtonBox::ButtonRole roleOnEscape {QDialogButtonBox::RejectRole};

    /** A command's panel that works as an edit without being one -- one that
     * makes or changes an object, as TechDraw's do. Escape treats it as an
     * edit's: it ends nothing and the status bar says what does, unless
     * "Escape ends the edit" is ticked; End edit and Cancel edit end it with
     * its OK and its Cancel (Gui::EditEnd). Off by default.
     */
    void setEditLike(bool on) {
        editLike = on;
    }
    bool isEditLike() const {
        return editLike;
    }

    /// Defines whether a task dialog must be closed if the document changed the
    /// active transaction.
    void setAutoCloseOnTransactionChange(bool on) {
        autoCloseTransaction = on;
    }
    bool isAutoCloseOnTransactionChange() const {
        return autoCloseTransaction;
    }

    /** @name Closing with what the dialog was opened for
     *  Upstream's switches (docs/TaskPanelPerView.md sec 5.4), each off
     *  by default. A dialog that sets one is told by the matching
     *  autoClosedOn...() and then removed; it is neither accepted nor
     *  rejected.
     */
    //@{
    /// Close when the edit running in the dialog's view is left
    void setAutoCloseOnResetEdit(bool on) {
        autoCloseResetEdit = on;
    }
    bool isAutoCloseOnResetEdit() const {
        return autoCloseResetEdit;
    }
    /// Close when the document the dialog names (setDocumentName), or
    /// the document of its view, is closed
    void setAutoCloseOnDeletedDocument(bool on) {
        autoCloseDeletedDocument = on;
    }
    bool isAutoCloseOnDeletedDocument() const {
        return autoCloseDeletedDocument;
    }
    /** Be told when the dialog's view is closed.
     *
     * A dialog never outlives its view: there is nobody left to answer
     * it. One that sets this is told by autoClosedOnClosedView(); any
     * other is rejected.
     */
    void setAutoCloseOnClosedView(bool on) {
        autoCloseClosedView = on;
    }
    bool isAutoCloseOnClosedView() const {
        return autoCloseClosedView;
    }
    //@}

    /** Close when \a obj is deleted: name every object the dialog stands on.
     *
     * What it was opened for, and what it has made as it opened. An object in
     * edit is not deleted until its edit ends, but a panel that makes
     * something is no edit, and Delete is offered while it is open. With one
     * of its objects gone the dialog is rejected, as it is with its view
     * gone, and closed whatever it answers.
     *
     * The objects are held by name. One that is back by the time the event
     * that deleted it is over closes nothing.
     */
    void closeWith(const App::DocumentObject* obj);
    /** The same for a panel whose objects change while it is open: made with
     * its first change, or picked anew. \a held tells them as they are kept
     * now (App::HeldObject::name()), one without a name for none.
     */
    void closeWith(std::function<std::vector<App::DocumentObjectT>()> held);
    /// Whether \a obj is one named to closeWith()
    bool standsOn(const App::DocumentObject& obj) const;
    /// Whether one of the objects named to closeWith() is not there
    bool lacksObject() const;

    const std::string& getDocumentName() const
    { return documentName; }
    void setDocumentName(const std::string& doc)
    { documentName = doc; }

    /** The view this dialog belongs to (docs/TaskPanelPerView.md sec 3).
     *
     * Named when the dialog is shown: the view Control().showDialog() was
     * given, else the view being handled at that moment. Nobody before
     * that, and for a dialog shown with no view to name.
     */
    const TaskOwner& owner() const
    { return taskOwner; }
    /// The owner's desktop view, or null. Upstream's name for it.
    MDIView* getAssociatedView() const;
    /*!
      Indicates whether this task dialog allows other commands to modify
      the document while it is open.
    */
    virtual bool isAllowedAlterDocument() const
    { return false; }
    /*!
      Indicates whether this task dialog allows other commands to modify
      the 3d view while it is open.
    */
    virtual bool isAllowedAlterView() const
    { return true; }
    /*!
      Indicates whether this task dialog allows other commands to modify
      the selection while it is open.
    */
    virtual bool isAllowedAlterSelection() const
    { return true; }
    virtual bool needsFullSpace() const
    { return false; }
    /*!
      Whether the view this dialog is shown for selects into an instance of
      its own while the dialog is open (docs/TaskPanelPerView.md sec 12):
      what is picked for the dialog, and the gate it sets, then stay out of
      the other views. A dialog that works on the selection every view
      shares says false.
    */
    virtual bool usesOwnSelection() const
    { return true; }
    /*!
      Whether this dialog holds a transaction open across the user's work,
      to be aborted by its Cancel. Such a dialog shares its document with
      no other: another view's dialog opening its own would commit this
      one's work in progress (docs/TaskPanelPerView.md sec 8). One that
      makes each change a step of its own and takes back its own steps on
      Cancel says false, and with PerViewEdit on may be open beside another
      view's dialog of the same document (docs/HandsOnQueue.md entry 232).
    */
    virtual bool holdsTransaction() const
    { return true; }

public:
    /// is called by the framework when the dialog is opened
    virtual void open();
    /// is called by the framework when the dialog is closed
    virtual void closed();
    /// is called by the framework when the dialog is automatically closed due to
    /// changing the active transaction
    virtual void autoClosedOnTransactionChange();
    /// is called by the framework when the dialog is automatically closed due to
    /// leaving the edit of its view
    virtual void autoClosedOnResetEdit();
    /// is called by the framework when the dialog is automatically closed due to
    /// closing its document
    virtual void autoClosedOnDeletedDocument();
    /// is called by the framework when the dialog is automatically closed due to
    /// closing its view
    virtual void autoClosedOnClosedView();
    /** Called when the dialog becomes the one its user is working in, and
     * when it stops being so (docs/TaskPanelPerView.md sec 4.3).
     *
     * A dialog is active while its view is the active one: first after
     * open(), then every time its view is come back to. deactivate()
     * ends each activate(), the last one before closed(). They are for
     * what a dialog holds outside its own widgets and only one dialog can
     * hold at a time: an event filter on the main window, a cursor. The
     * selection gate is not among them -- a dialog's view selects into
     * an instance of its own, gate included (sec 12).
     *
     * A served client's dialog is active from open() to closed(): its
     * view is the only one its client has.
     */
    virtual void activate();
    virtual void deactivate();
    /// is called by the framework if a button is clicked which has no accept or reject role
    virtual void clicked(int);
    /// is called by the framework if the dialog is accepted (Ok)
    virtual bool accept();
    /// is called by the framework if the dialog is rejected (Cancel)
    virtual bool reject();
    /// is called by the framework if the user press the help button 
    virtual void helpRequested();

    void emitDestructionSignal() {
        Q_EMIT aboutToBeDestroyed();
    }
    
Q_SIGNALS:
    void aboutToBeDestroyed();
    
protected:
    /// Deletes the closed dialog so that it takes off no selection gate set
    /// since (register 1213)
    bool event(QEvent *ev) override;

    QPointer<QDialogButtonBox> buttonBox;
    /// List of TaskBoxes of that dialog
    std::vector<QWidget*> Content;
    ButtonPosition pos;

private:
    std::string documentName;
    TaskOwner taskOwner;
    bool escapeButton;
    bool autoCloseTransaction;
    bool autoCloseResetEdit {false};
    bool autoCloseDeletedDocument {false};
    bool autoCloseClosedView {false};
    bool editLike {false};
    /// What closeWith() was given
    std::vector<App::DocumentObjectT> objects;
    std::function<std::vector<App::DocumentObjectT>()> heldObjects;
    /// All of them, each with a name
    std::vector<App::DocumentObjectT> objectsStoodOn() const;
    /// The last selection gate there was as it was closed
    std::optional<unsigned long> lastGate;

    friend class TaskDialogAttorney;
};

class TaskDialogAttorney {
private:
    static void setButtonBox(TaskDialog* dlg, QDialogButtonBox* box) {
        dlg->buttonBox = box;
    }
    static QDialogButtonBox* getButtonBox(TaskDialog* dlg) {
        return dlg->buttonBox;
    }
    /// After closed(): what gate is set from now on is not the dialog's
    static void endGates(TaskDialog* dlg);
    /// The owner is the showing's to name, once: Control().showDialog().
    static void setOwner(TaskDialog* dlg, const TaskOwner& owner) {
        dlg->taskOwner = owner;
    }

    friend class TaskDialogPy;
    friend class TaskView;
    friend class Gui::ControlSingleton;
    /// a dialog's button box, for the dialogs open before it started
    friend class Gui::Fw::PanelMirror;
};

} //namespace TaskView
} //namespace Gui

#endif // GUI_TASKVIEW_TASKDIALOG_H
