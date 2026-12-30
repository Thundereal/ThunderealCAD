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

#include "PreCompiled.h"

#ifndef _PreComp_
# include <QAbstractSpinBox>
# include <QActionEvent>
# include <QApplication>
# include <QCursor>
# include <QLabel>
# include <QLineEdit>
# include <QMdiSubWindow>
# include <QPointer>
# include <QPushButton>
# include <QStackedWidget>
# include <QTimer>
# include <QComboBox>
# include <QDockWidget>
# include <QScrollBar>
#endif

#include <optional>

#include <App/AutoTransaction.h>
#include <App/Document.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Gui/ActionFunction.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/MainWindowParams.h>
#include <Gui/MDIView.h>
#include <Gui/View3DInventor.h>
#include <Gui/ViewerContext.h>
#include <Gui/ViewParams.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Gui/Widgets.h>

#include <Base/Console.h>
#include <Gui/EscapeEndsEditNotice.h>
#include <Gui/WidgetBlinker.h>
#include "TaskView.h"
#include "TaskDialog.h"
#include "TaskEditControl.h"
#include "TaskPanelHost.h"
#include "TaskTextFit.h"
#include <Gui/Control.h>

#include <Gui/QSint/actionpanel/taskgroup_p.h>
#include <Gui/QSint/actionpanel/taskheader_p.h>
#include <Gui/QSint/actionpanel/freecadscheme.h>

FC_LOG_LEVEL_INIT("TaskView", true, true)


using namespace Gui::TaskView;
namespace sp = std::placeholders;

namespace {
/// The view the main window's user is working in. Not the view being
/// handled (TaskOwner::current()): a client's request does not change
/// what the desktop's task view shows.
Gui::TaskOwner activeOwner()
{
    Gui::MainWindow *mw = Gui::getMainWindow();
    return Gui::TaskOwner(mw ? mw->activeWindow() : nullptr);
}

/// Whether \a view is in the tab the main window shows -- the active
/// view's -- or stands in a window of its own. Not asked of the widgets:
/// a view in a tab behind the shown one is as visible as any to Qt.
bool inSight(const Gui::MDIView *view)
{
    auto tabOf = [](const QWidget *w) -> const QWidget* {
        for (; w; w = w->parentWidget()) {
            if (qobject_cast<const QMdiSubWindow*>(w))
                return w;
        }
        return nullptr;
    };
    const QWidget *its = tabOf(view);
    if (!its)
        return true;
    Gui::MainWindow *mw = Gui::getMainWindow();
    Gui::MDIView *active = mw ? mw->activeWindow() : nullptr;
    return active && tabOf(active) == its;
}

/// Between its boxes a page shows the task view's ground. A scroll area has
/// its widget paint one of its own, the palette's: light round the boxes of a
/// dark look where the desktop is light.
void onGroundOfTaskView(QScrollArea *area)
{
    area->viewport()->setAutoFillBackground(false);
    area->widget()->setAutoFillBackground(false);
}

/// The scroll area of a page. In the overlay look it draws no frame: Qt's
/// windows11 style fills a frame with the ground of a list, and the boxes stood
/// on that over the 3D view (register 1520). Not by the frame's shape, which
/// would move what is in it.
class PageScrollArea: public QScrollArea
{
public:
    using QScrollArea::QScrollArea;

protected:
    bool event(QEvent *ev) override
    {
        // its own paint event: the viewport's comes by viewportEvent()
        if (ev->type() == QEvent::Paint && testAttribute(Qt::WA_NoSystemBackground))
            return true;
        return QScrollArea::event(ev);
    }
};

/// What a dialog is called where its page stands apart from the task
/// view: the title of the first of its boxes that has one -- of those it
/// shows, when it shows any. A sketch's first box is its tool's, hidden
/// until a tool has something to ask.
QString titleOf(const Gui::TaskView::TaskInfo &info)
{
    for (bool shownOnly : {true, false}) {
        for (QWidget *widget : info.contents) {
            if (shownOnly && widget->isHidden())
                continue;
            if (auto group = qobject_cast<QSint::ActionGroup*>(widget)) {
                if (!group->headerText().isEmpty())
                    return group->headerText();
            }
            if (!widget->windowTitle().isEmpty())
                return widget->windowTitle();
        }
    }
    return Gui::TaskView::TaskView::tr("Task panel");
}

/// Whether \a dialog is an edit's: its document is in edit, or it works
/// as one (TaskDialog::setEditLike). A dialog with no document, or of one
/// that is not editing, is a plain task.
bool isEditDialog(const Gui::TaskView::TaskDialog *dialog)
{
    if (dialog->isEditLike())
        return true;
    Gui::Document *doc = Gui::Application::Instance->getDocument(
        dialog->getDocumentName().c_str());
    return doc && doc->getInEdit();
}
} // namespace


//**************************************************************************
//**************************************************************************
// TaskWidget
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskWidget::TaskWidget( QWidget *parent)
    : QWidget(parent)
{

}

TaskWidget::~TaskWidget() = default;

//**************************************************************************
//**************************************************************************
// TaskGroup
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskGroup::TaskGroup(QWidget *parent)
    : QSint::ActionBox(parent)
{
}

TaskGroup::TaskGroup(const QString & headerText, QWidget *parent)
    : QSint::ActionBox(headerText, parent)
{
}

TaskGroup::TaskGroup(const QPixmap & icon, const QString & headerText, QWidget *parent)
    : QSint::ActionBox(icon, headerText, parent)
{
}

TaskGroup::~TaskGroup() = default;

void TaskGroup::actionEvent (QActionEvent* e)
{
    QAction *action = e->action();
    switch (e->type()) {
    case QEvent::ActionAdded:
        {
            this->createItem(action);
            break;
        }
    case QEvent::ActionChanged:
        {
            break;
        }
    case QEvent::ActionRemoved:
        {
            // cannot change anything
            break;
        }
    default:
        break;
    }
}

//**************************************************************************
//**************************************************************************
// TaskBox
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskBox::TaskBox(QWidget *parent)
  : QSint::ActionGroup(parent), wasShown(false)
{
    // override vertical size policy because otherwise task dialogs
    // whose needsFullSpace() returns true won't take full space.
    myGroup->setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
	connect(myHeader, SIGNAL(activated()), this, SIGNAL(toggledExpansion()));
    m_foldDirection = 1;
}

TaskBox::TaskBox(const QString &title, bool expandable, QWidget *parent)
  : QSint::ActionGroup(title, expandable, parent), wasShown(false)
{
    // override vertical size policy because otherwise task dialogs
    // whose needsFullSpace() returns true won't take full space.
    myGroup->setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
	connect(myHeader, SIGNAL(activated()), this, SIGNAL(toggledExpansion()));
    m_foldDirection = 1;
}

TaskBox::TaskBox(const QPixmap &icon, const QString &title, bool expandable, QWidget *parent)
    : QSint::ActionGroup(icon, title, expandable, parent), wasShown(false)
{
    // override vertical size policy because otherwise task dialogs
    // whose needsFullSpace() returns true won't take full space.
    myGroup->setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
	connect(myHeader, SIGNAL(activated()), this, SIGNAL(toggledExpansion()));
    m_foldDirection = 1;
}

QSize TaskBox::minimumSizeHint() const
{
    // ActionGroup returns a size of 200x100 which leads to problems
    // when there are several task groups in a panel and the first
    // one is collapsed. In this case the task panel doesn't expand to
    // the actually required size and all the remaining groups are
    // squeezed into the available space and thus the widgets in there
    // often can't be used any more.
    // To fix this problem minimumSizeHint() is implemented to again
    // respect the layout's minimum size.
    // Across, the layout's alone: ActionGroup's fixed 200 made every box,
    // an idle watcher's of a few short entries too, 200 px wide at least,
    // cut and scrolled in a Combo View narrower than that; a title and an
    // entry elide their text instead (register 771)
    QSize s1 = QSint::ActionGroup::minimumSizeHint();
    QSize s2 = QWidget::minimumSizeHint();
    return {s2.width(), qMax(s1.height(), s2.height())};
}

TaskBox::~TaskBox() = default;

void TaskBox::showEvent(QShowEvent*)
{
    wasShown = true;
}

void TaskBox::hideGroupBox()
{
    if (!wasShown) {
        // get approximate height
        int h=0;
        int ct = groupLayout()->count();
        for (int i=0; i<ct; i++) {
            QLayoutItem* item = groupLayout()->itemAt(i);
            if (item && item->widget()) {
                QWidget* w = item->widget();
                h += w->height();
            }
        }

        m_tempHeight = m_fullHeight = h;
        // For the very first time the group gets shown
        // we cannot do the animation because the layouting
        // is not yet fully done
        m_foldDelta = 0;
    }
    else {
        m_tempHeight = m_fullHeight = myGroup->height();
        m_foldDelta = m_fullHeight / myScheme->groupFoldSteps;
    }

    m_foldStep = 0.0;
    m_foldDirection = -1;

    // make sure to have the correct icon
    bool block = myHeader->blockSignals(true);
    myHeader->fold();
    myHeader->blockSignals(block);

    myDummy->setFixedHeight(0);
    myDummy->hide();
    myGroup->hide();

    m_foldPixmap = QPixmap();
    setFixedHeight(myHeader->height());
    setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);

    Q_EMIT toggledExpansion();
}

int TaskBox::foldDirection() const
{
    return m_foldDirection;
}

bool TaskBox::isGroupVisible() const
{
    return myGroup->isVisible();
}

void TaskBox::actionEvent (QActionEvent* e)
{
    QAction *action = e->action();
    switch (e->type()) {
    case QEvent::ActionAdded:
        {
            auto label = new QSint::ActionLabel(action, this);
            this->addActionLabel(label, true, false);
            break;
        }
    case QEvent::ActionChanged:
        {
            break;
        }
    case QEvent::ActionRemoved:
        {
            // cannot change anything
            break;
        }
    default:
        break;
    }
}

//**************************************************************************
//**************************************************************************
// TaskPanel
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskPanel::TaskPanel(QWidget *parent)
  : QSint::ActionPanel(parent)
{
}

TaskPanel::~TaskPanel() = default;

QSize TaskPanel::minimumSizeHint() const
{
    // ActionPanel returns a size of 200x150 which leads to problems
    // when there are several task groups in the panel and the first
    // one is collapsed. In this case the task panel doesn't expand to
    // the actually required size and all the remaining groups are
    // squeezed into the available space and thus the widgets in there
    // often can't be used any more.
    // To fix this problem minimumSizeHint() is implemented to again
    // respect the layout's minimum size.
    // Across, the layout's alone, as TaskBox::minimumSizeHint() (register
    // 771): an empty idle page asked for ActionPanel's fixed 200 and scrolled
    QSize s1 = QSint::ActionPanel::minimumSizeHint();
    QSize s2 = QWidget::minimumSizeHint();
    return {s2.width(), qMax(s1.height(), s2.height())};
}

//**************************************************************************
//**************************************************************************
// TaskPage
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskPage::TaskPage(QWidget *parent)
    : QWidget(parent)
{
    // Laid out as the task view lays out its own scroll area, so that a
    // dialog's page stands exactly where the one shared panel stood.
    this->layout = new QVBoxLayout(this);
    this->layout->setContentsMargins(0, 0, 0, 0);
    this->layout->setSpacing(0);
    this->scrollarea = new PageScrollArea(this);
    this->layout->addWidget(scrollarea, 1);

    panel = new TaskPanel(this);
    QSizePolicy sizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
    sizePolicy.setHorizontalStretch(0);
    sizePolicy.setVerticalStretch(0);
    sizePolicy.setHeightForWidth(panel->sizePolicy().hasHeightForWidth());
    panel->setSizePolicy(sizePolicy);
    panel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
    this->scrollarea->setWidget(panel);
    this->scrollarea->setWidgetResizable(true);
    onGroundOfTaskView(scrollarea);
    this->scrollarea->setMinimumWidth(200);
    // The task view asks its dock for the room its page needs across
    // (TaskView::contentWidth(), registers 480 and 501); what does not fit
    // DOWN is scrolled. QScrollArea takes
    // its size hint from its widget the FIRST time it is asked and keeps
    // it, and the one panel every dialog used to share was first asked at
    // start-up, empty. A page asked with its dialog's content in it would
    // have its dock widened to fit, so it is asked here, empty as well.
    (void)this->scrollarea->sizeHint();
    textFit = new TaskTextFit(panel, scrollarea);
}

TaskPage::~TaskPage() = default;

//**************************************************************************
//**************************************************************************
// TaskView
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskView::TaskView(QWidget *parent)
    : QWidget(parent)
{
    //addWidget(new TaskEditControl(this));
    //addWidget(new TaskAppearance(this));
    //addStretch();
    
    dockDragged = MainWindowParams::getTaskDockDragged();
    dockOwnWidth = dockDragged ? 0 : MainWindowParams::getTaskDockOwnWidth();

    this->setAutoFillBackground(true);
    this->layout = new QVBoxLayout(this);
    this->layout->setSpacing(0);
    this->stack = new QStackedWidget(this);
    this->layout->addWidget(stack, 1);
    // Page 0, the watchers'. A page per open dialog follows it.
    this->scrollarea = new PageScrollArea(stack);
    this->stack->addWidget(scrollarea);

    taskPanel = new TaskPanel(this);
    QSizePolicy sizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);
    sizePolicy.setHorizontalStretch(0);
    sizePolicy.setVerticalStretch(0);
    sizePolicy.setHeightForWidth(taskPanel->sizePolicy().hasHeightForWidth());
    taskPanel->setSizePolicy(sizePolicy);
    taskPanel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
    this->scrollarea->setWidget(taskPanel);
    this->scrollarea->setWidgetResizable(true);
    onGroundOfTaskView(scrollarea);
    // this->scrollarea->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    // Its own least width, as adjustMinimumSizeHint() sets it later: a fixed
    // 200 until then held the dock at 224 while the main window restored its
    // state, and a dock the user had dragged narrower came back wider
    // (register 771: 200 -> 224)
    this->scrollarea->setMinimumWidth(this->scrollarea->minimumSizeHint().width());

    // Where the panels are, when the page shown is the watchers' and a
    // dialog is open for another view: a box above the watchers with a
    // button per view. Hidden while it has nothing to say.
    auto hintBox = new TaskBox(Gui::BitmapFactory().pixmap("edit-edit.svg"),
                               tr("Task panel in another view"), false, nullptr);
    hintBox->setObjectName(QStringLiteral("taskPanelElsewhere"));
    auto hintBody = new QWidget(hintBox);
    this->hintRows = new QVBoxLayout(hintBody);
    this->hintRows->setContentsMargins(0, 0, 0, 0);
    hintBox->groupLayout()->addWidget(hintBody);
    this->hint = hintBox;
    taskPanel->addWidget(hint);
    taskPanel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
    hint->hide();

    this->parking = new QWidget(this);
    this->parking->hide();

    Gui::SelectionRoom().Attach(this);

    //NOLINTBEGIN
    connectApplicationActiveDocument =
    App::GetApplication().signalActiveDocument.connect
        (std::bind(&Gui::TaskView::TaskView::slotActiveDocument, this, sp::_1));
    connectApplicationDeleteDocument = 
    App::GetApplication().signalDeletedDocument.connect
        (std::bind(&Gui::TaskView::TaskView::slotDeletedDocument, this));
    connectApplicationUndoDocument = 
    App::GetApplication().signalUndoDocument.connect
        (std::bind(&Gui::TaskView::TaskView::slotUndoDocument, this, sp::_1));
    connectApplicationRedoDocument = 
    App::GetApplication().signalRedoDocument.connect
        (std::bind(&Gui::TaskView::TaskView::slotRedoDocument, this, sp::_1));
    if (Gui::Application::Instance) {
        // The view, not the document: two views of one document are two
        // owners (docs/TaskPanelPerView.md sec 5.1)
        connectApplicationActivateView =
        Gui::Application::Instance->signalActivateView.connect
            (std::bind(&Gui::TaskView::TaskView::slotActivateView, this, sp::_1));
        connectApplicationCloseView =
        Gui::Application::Instance->signalCloseView.connect
            (std::bind(&Gui::TaskView::TaskView::slotViewClosed, this, sp::_1));
        connectApplicationResetEdit =
        Gui::Application::Instance->signalResetEdit.connect
            (std::bind(&Gui::TaskView::TaskView::slotResetEdit, this, sp::_1));
        connectApplicationChangedView =
        Gui::Application::Instance->signalChangedView.connect
            (std::bind(&Gui::TaskView::TaskView::slotChangedView, this, sp::_1, sp::_2));
    }
    // Ahead of every other listener, the GUI's own above all: that one
    // closes the document's views (Gui::Document::beforeDelete) before it
    // says anything itself, and a view closed with a dialog rejects it.
    connectGuiDeleteDocument =
    App::GetApplication().signalDeleteDocument.connect(
        [this](const App::Document &doc) {
            Gui::Document *gdoc = Gui::Application::Instance
                ? Gui::Application::Instance->getDocument(&doc) : nullptr;
            if (gdoc)
                slotDeleteDocument(*gdoc);
        }, fastsignals::at_front);
    connectApplicationDeletedObject = App::GetApplication().signalDeletedObject.connect(
        [this](const App::DocumentObject &obj) { slotDeletedObject(obj); });

    this->timer = new QTimer(this);
    this->timer->setSingleShot(true);
    connect(this->timer, &QTimer::timeout, this, &TaskView::onUpdateWatcher);
    //NOLINTEND

    updateWatcher();
}

TaskView::~TaskView()
{
    goingAway = true;
    connectApplicationActiveDocument.disconnect();
    connectApplicationDeleteDocument.disconnect();
    connectApplicationUndoDocument.disconnect();
    connectApplicationRedoDocument.disconnect();
    connectApplicationActivateView.disconnect();
    connectApplicationCloseView.disconnect();
    connectApplicationResetEdit.disconnect();
    connectApplicationChangedView.disconnect();
    connectGuiDeleteDocument.disconnect();
    connectApplicationDeletedObject.disconnect();
    Gui::SelectionRoom().Detach(this);

    // The pages in the views come back first: they go with this task
    // view, as the ones in its stack do.
    for (TaskInfo &info : taskInfos) {
        if (TaskPanelHost *host = info.host) {
            info.host = nullptr;
            if (TaskPage *page = host->takePage())
                page->setParent(parking);
            delete host;
        }
    }

    if (ActiveWatcher.size()) {
        auto panel = Gui::Control().taskPanel();
        if (panel && panel != this)
            panel->takeTaskWatcher(this);
    }
    clearTaskWatcher();
}

bool TaskView::isEmpty(bool includeWatcher) const
{
    // A dialog whose page is in its view is not this task view's content
    // (docs/TaskPanelPerView.md sec 5.3)
    for (const TaskInfo &info : taskInfos) {
        if (!info.host)
            return false;
    }
    // A contextual panel counts while it is shown, which is while a view
    // of its document is the active one
    for (const ContextualPanel &panel : contextualPanels) {
        if (panel.widget->parentWidget() != parking)
            return false;
    }

    if (includeWatcher) {
        for (auto * watcher : ActiveWatcher) {
            if (watcher->shouldShow())
                return false;
        }
    }
    return true;
}

void TaskView::acceptEditingKeys(QEvent* event)
{
    // Workaround for a limitation in Qt (#0003794)
    // Line edits and spin boxes don't handle the key combination
    // Shift+Keypad button (if NumLock is activated)
    if (event->type() == QEvent::ShortcutOverride) {
        QWidget* focusWidget = qApp->focusWidget();
        bool isLineEdit = qobject_cast<QLineEdit*>(focusWidget);
        bool isSpinBox = qobject_cast<QAbstractSpinBox*>(focusWidget);

        if (isLineEdit || isSpinBox) {
            QKeyEvent * kevent = static_cast<QKeyEvent*>(event);
            Qt::KeyboardModifiers ShiftKeypadModifier = Qt::ShiftModifier | Qt::KeypadModifier;
            if (kevent->modifiers() == Qt::NoModifier ||
                kevent->modifiers() == Qt::ShiftModifier ||
                kevent->modifiers() == Qt::KeypadModifier ||
                kevent->modifiers() == ShiftKeypadModifier) {
                switch (kevent->key()) {
                case Qt::Key_Delete:
                case Qt::Key_Home:
                case Qt::Key_End:
                case Qt::Key_Backspace:
                case Qt::Key_Left:
                case Qt::Key_Right:
                    kevent->accept();
                default:
                    break;
                }
            }
        }
    }
}

bool TaskView::event(QEvent* event)
{
    acceptEditingKeys(event);
    // Shown, or hidden behind the Combo View's Model tab: what it needs
    // across changes with it (contentWidth()), and the dock follows
    if ((event->type() == QEvent::Show || event->type() == QEvent::Hide)
            && !event->spontaneous() && currentTaskInfo())
        triggerMinimumSizeHint();
    return QWidget::event(event);
}

void TaskView::keyPressEvent(QKeyEvent* ke)
{
    // The page that is shown
    if (TaskInfo *info = currentTaskInfo())
        pageKeyPress(info->page, ke);
    else
        QWidget::keyPressEvent(ke);
}

void TaskView::pageKeyPress(TaskPage *page, QKeyEvent* ke)
{
    // The dialog of THAT page, by its own pointers: a click below may
    // close the dialog and take its entry with it.
    TaskInfo *info = nullptr;
    for (TaskInfo &it : taskInfos) {
        if (it.page == page)
            info = &it;
    }
    TaskDialog *ActiveDialog = info ? info->ActiveDialog : nullptr;
    TaskEditControl *ActiveCtrl = info ? info->ActiveCtrl : nullptr;
    if (ActiveCtrl && ActiveDialog) {
        if (ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter) {
            // spin box uses Key_Return to signal finish editing. At least for
            // PartDesign, most task panel disable spin box keyboard tracking,
            // therefore it expects the user press enter key to confirm.
            QWidget* focusWidget = qApp->focusWidget();
            if(qobject_cast<QAbstractSpinBox*>(focusWidget))
                return;

            // get all buttons of the complete task dialog
            QList<QPushButton*> list = page->findChildren<QPushButton*>();
            for (int i=0; i<list.size(); ++i) {
                QPushButton *pb = list.at(i);
                if (pb->isDefault() && pb->isVisible()) {
                    if (pb->isEnabled()) {
#if defined(FC_OS_MACOSX)
                        // #0001354: Crash on using Enter-Key for confirmation of chamfer or fillet entries
                        QPoint pos = QCursor::pos();
                        QCursor::setPos(pb->parentWidget()->mapToGlobal(pb->pos()));
#endif
                        pb->click();
#if defined(FC_OS_MACOSX)
                        QCursor::setPos(pos);
#endif
                    }
                    return;
                }
            }
        }
        else if (ke->key() == Qt::Key_Escape && WidgetBlinker::escapeArmed()) {
            // A pick button waiting for a selection: Esc ends its waiting
            // before anything else, the panel stays (register 369)
            ke->accept();
        }
        else if (ke->key() == Qt::Key_Escape && ActiveDialog->isEscapeButtonEnabled()
                 && (ViewParams::getEscapeEndsEdit() || !isEditDialog(ActiveDialog))) {
            // An edit's dialog ends the edit by Std_ResetEdit, not by Escape,
            // unless the user asked for Escape back (docs/HandsOnQueue.md
            // entry 203); a dialog that is no edit keeps its Cancel on it.
            // get only the buttons of the button box
            QDialogButtonBox* box = ActiveCtrl->standardButtons();
            QList<QAbstractButton*> list = box->buttons();
            for (int i=0; i<list.size(); ++i) {
                QAbstractButton *pb = list.at(i);
                if (box->buttonRole(pb) == ActiveDialog->roleOnEscape) {
                    if (pb->isEnabled()) {
#if defined(FC_OS_MACOSX)
                        // #0001354: Crash on using Enter-Key for confirmation of chamfer or fillet entries
                        QPoint pos = QCursor::pos();
                        QCursor::setPos(pb->parentWidget()->mapToGlobal(pb->pos()));
#endif
                        pb->click();
#if defined(FC_OS_MACOSX)
                        QCursor::setPos(pos);
#endif
                    }
                    return;
                }
            }

            // In case a task panel has no Close or Cancel button
            // then invoke resetEdit() directly
            // See also ViewProvider::eventCallback
            auto func = new Gui::TimerFunction();
            func->setAutoDelete(true);
            Gui::Document* doc = Gui::Application::Instance->getDocument(ActiveDialog->getDocumentName().c_str());
            if (doc) {
                func->setFunction([doc](){
                    doc->resetEdit();
                });
                func->singleShot(0);
            }
        }
        else if (ke->key() == Qt::Key_Escape && ActiveDialog->isEscapeButtonEnabled()) {
            // An edit's dialog, which Escape no longer ends (above): say
            // what does, in the edit's view
            EscapeEndsEditNotice::offerInActiveView(ActiveDialog->getDocumentName().c_str(),
                                                    ActiveDialog->isEditLike());
        }
    }
}

void TaskView::triggerMinimumSizeHint()
{
    // NOLINTNEXTLINE
    QTimer::singleShot(100, this, &TaskView::adjustMinimumSizeHint);
}

void TaskView::adjustMinimumSizeHint()
{
    QScrollArea *area = scrollarea;
    if (TaskInfo *info = currentTaskInfo()) {
        area = info->page->scrollarea;
        // a dialog's page only: its forms' own floors (854)
        if (info->page->panel)
            TaskTextFit::raiseFormFloors(info->page->panel);
    }
    QSize ms = area->minimumSizeHint();
    area->setMinimumWidth(ms.width());
    // The dock's width before it reads the new least width: the main window's
    // layout widens it to that on its own, before fitDock() runs, which then
    // found the dock as wide as the need and kept no width to go back to
    // (logged: need 384, now 384, no user width; after the edit 431 stayed)
    int before = 0;
    for (QWidget *w = parentWidget(); w; w = w->parentWidget()) {
        if (auto dock = qobject_cast<QDockWidget*>(w)) {
            before = dock->width();
            break;
        }
    }
    // what holds the task view reads its least width again: a dock, an
    // overlay (OverlayTabWidget::fitAcross)
    updateGeometry();
    fitDock(before);
}

int TaskView::contentWidth() const
{
    // Only a dialog's page, shown, asks for room (ruled 2026-12-17): the idle
    // page's task watchers, and a Tasks tab behind the Model tab, keep the
    // user's width. Stage 18 started the 3D view at 871 px in a 1400 px
    // window (836 on Linux, 978 before): the docked Combo View widened for
    // the idle page's task watchers, which no one had asked to see.
    const TaskInfo *info = currentTaskInfo();
    if (!info || !isVisible())
        return 0;
    const QScrollArea *area = info->page->scrollarea;
    const QWidget *panel = info->page->panel;
    if (!area || !panel)
        return 0;
    // The panel's least width: a box asks only for its layout now, no 200 px
    // floor (register 771), so this is the width at which nothing is cut --
    // not the preferred width, which stretches every field (the Pad 431 px).
    // A panel whose texts may go down to a few letters has them whole now if
    // there is room: its least width is the one with the few letters
    const int least = info->page->textFit->leastWidth();
    int need = (least > 0 ? least : panel->minimumSizeHint().width()) + aroundPanel(info);
    if (auto mw = getMainWindow())
        need = std::min(need, mw->width() / 2);
    return need;
}

int TaskView::aroundPanel(const TaskInfo *info) const
{
    const QScrollArea *area = info->page->scrollarea;
    const QMargins m = layout->contentsMargins();
    return 2 * area->frameWidth() + area->verticalScrollBar()->sizeHint().width()
        + m.left() + m.right();
}

int TaskView::wholeTextWidth() const
{
    const int least = contentWidth();
    if (least <= 0)
        return 0;
    const TaskInfo *info = currentTaskInfo();
    const int whole = info->page->textFit->wholeWidth();
    if (whole <= 0)
        return 0;
    int need = whole + aroundPanel(info);
    // a third of the window is as much as texts alone are worth: beyond it
    // they end in "..."
    if (auto mw = getMainWindow())
        need = std::min(need, mw->width() / 3);
    return std::max(need, least);
}

// A box of nothing but titles and command entries: a watcher's commands
static bool onlyActionLabels(QLayout *layout)
{
    if (!layout)
        return false;
    for (int i = 0; i < layout->count(); ++i) {
        QLayoutItem *item = layout->itemAt(i);
        if (QWidget *w = item->widget()) {
            if (!qobject_cast<QSint::ActionLabel*>(w))
                return false;
        }
        else if (QLayout *sub = item->layout()) {
            if (!onlyActionLabels(sub))
                return false;
        }
    }
    return true;
}

int TaskView::idleCommandWidth() const
{
    int box = 0;
    for (TaskWatcher *watcher : ActiveWatcher) {
        for (QWidget *w : watcher->getWatcherContent()) {
            auto tb = qobject_cast<TaskBox*>(w);
            if (tb && onlyActionLabels(tb->groupLayout()))
                box = std::max(box, tb->sizeHint().width());
        }
    }
    if (!box)
        return 0;
    int need = box + 2 * scrollarea->frameWidth()
        + scrollarea->verticalScrollBar()->sizeHint().width();
    if (QLayout *l = taskPanel->layout()) {
        const QMargins m = l->contentsMargins();
        need += m.left() + m.right();
    }
    const QMargins m = layout->contentsMargins();
    return need + m.left() + m.right();
}

QDockWidget *TaskView::dockToFit() const
{
    QDockWidget *dock = nullptr;
    for (QWidget *w = parentWidget(); w && !dock; w = w->parentWidget())
        dock = qobject_cast<QDockWidget*>(w);
    auto mw = getMainWindow();
    // docked only: an overlay fits its own across (OverlayTabWidget), and a
    // floating dock is the user's window
    if (!dock || !mw || dock->isFloating() || dock->parentWidget() != mw || !dock->isVisible())
        return nullptr;
    const Qt::DockWidgetArea area = mw->dockWidgetArea(dock);
    if (area != Qt::LeftDockWidgetArea && area != Qt::RightDockWidgetArea)
        return nullptr;
    return dock;
}

void TaskView::takeUserWidth()
{
    // Before the page is in: once it is, the main window's layout may widen
    // the dock to a least width the page has for a moment as it shows, before
    // fitDock() runs, and a width read then is not the user's (register 713:
    // the Pad's panel at 339 px, then 256, and the dock kept at 339 after
    // the edit). Not while the dock is widened already: dockUserWidth holds
    // the user's width then.
    if (dockUserWidth)
        return;
    if (QDockWidget *dock = dockToFit())
        dockSeenWidth = dock->width();
}

int TaskView::userDockWidth() const
{
    return dockOwnWidth > 0 ? dockOwnWidth : dockUserWidth;
}

void TaskView::keepOwnWidth(int width)
{
    // the first widening's: a later one starts from a widened width
    if (dockOwnWidth > 0 || width <= 0)
        return;
    dockOwnWidth = width;
    MainWindowParams::setTaskDockOwnWidth(width);
}

/** A dock whose least width grew for a moment is made wider where it stands,
 * and the main window's layout, which knows of no change, leaves it past the
 * window's edge (at the left, over the 3D view). Asked for the width it has
 * given the dock it does nothing: asked for another one, and then for that.
 */
static void layOutAgain(QMainWindow *mw, QDockWidget *dock)
{
    int end = mw->contentsRect().right() + 1;
    if (mw->dockWidgetArea(dock) == Qt::LeftDockWidgetArea) {
        const QWidget *central = mw->centralWidget();
        if (!central || !central->isVisible())
            return;
        end = central->x();
    }
    const int room = end - dock->x();
    if (room <= 0 || dock->width() <= room)
        return;
    mw->resizeDocks({dock}, {room + 1}, Qt::Horizontal);
    // two in a row are one change to the layout, and that is none
    mw->layout()->activate();
    mw->resizeDocks({dock}, {room}, Qt::Horizontal);
}

void TaskView::fitDock(int before)
{
    QDockWidget *dock = dockToFit();
    auto mw = getMainWindow();
    if (!dock)
        return;
    layOutAgain(mw, dock);
    // what a dialog's page needs, 0 with none shown: the idle need below is
    // not a page's, and a dock wider than the user's width is a widened one
    // only while a page is shown (register 713)
    const int pageNeed = contentWidth();
    int content = pageNeed;
    // A dock the user never dragged: as wide as the page's texts take whole.
    // Dragged, the width is theirs, widened to the least width only; the
    // texts it cuts end in "..."
    if (pageNeed > 0 && !dockDragged)
        content = std::max(content, wholeTextWidth());
    bool idle = false;
    // No dialog shown, a dock the user never dragged: as wide as the
    // watchers' command boxes need to show their titles and entries whole,
    // the widest this session, no more than a quarter of the window. Dragged,
    // the user's width wins and below it the titles elide (register 771:
    // Draft's idle "Modify Objects" cut and scrolled in a fresh profile's
    // 150 px Combo View). Shown only: a Tasks tab behind the Model tab asks
    // for nothing (501)
    if (!content && !dockDragged && isVisible()) {
        dockIdleNeed = std::max(dockIdleNeed, idleCommandWidth());
        content = dockIdleNeed;
        idle = content > 0;
    }
    int need = content + (dock->width() - width());
    if (idle)
        need = std::min(need, mw->width() / 4);
    const int now = dock->width();
    // The dock lands near the width asked of resizeDocks(), not on it (the
    // main window's layout rounds and shares): a few pixels off is still the
    // width it was widened to, not one the user dragged it to
    constexpr int slack = 8;
    // a width asked of resizeDocks() lands at the next layout pass
    if (dockAskedWidth && now - dockAskedWidth <= slack && dockAskedWidth - now <= slack)
        dockAskedWidth = 0;
    auto ask = [&](int width) {
        mw->resizeDocks({dock}, {width}, Qt::Horizontal);
        dockAskedWidth = width;
    };
    // A width is the user's when the user drags the dock's edge, and only
    // then (eventFilter()): judged by the width alone, the main window's own
    // widening to a new least width -- done before this runs -- passed for a
    // drag, and the dock went back to that width after the edits
    // (register 501: 254 -> 384)
    if (!watchedMainWindow) {
        mw->installEventFilter(this);
        watchedMainWindow = true;
    }
    FC_LOG("fitDock need " << need << " now " << now << " before " << before
           << " user " << dockUserWidth << " widened to " << dockWidenedTo
           << " seen " << dockSeenWidth << " asked " << dockAskedWidth);
    // A width asked that the layout did not give -- a least width the page had
    // for a moment held the dock wider -- is asked again once the need allows
    // it. Left pending, it stopped every rule below, and the next dialog took
    // the width the dock was held at for the user's (771b: the Pad's 299 kept
    // after the edits, logged "need 270 now 299 asked 270"). A drag drops it
    // (eventFilter())
    if (dockAskedWidth && now > dockAskedWidth + slack && need <= dockAskedWidth) {
        ask(dockAskedWidth);
        return;
    }
    // The idle need is the dock's own width, not a widening to go back from
    // (771): kept on a switch to the Model tab, and the width a dialog's
    // widening goes back to. Taken as the user's width, it was undone on the
    // next switch, and the dock then knew no width to return to after the
    // edits (Combo View: 270 -> 396 kept)
    if (idle) {
        if (dockUserWidth && dockUserWidth < need) {
            keepOwnWidth(dockUserWidth);
            dockUserWidth = need;
        }
        else if (!dockUserWidth && need > now) {
            keepOwnWidth(now);
            ask(need);
            dockSeenWidth = need;
            return;
        }
    }
    // No dialog's page shown -- idle, or its Tasks tab behind the Model tab --
    // and the dock widened by the main window's layout alone: not a drag,
    // which eventFilter() records at the release, so the width last seen is
    // still the user's and the dock goes back to it, as far as the need lets
    // it (771: the Model tab shown during the Pad's edit kept 299). With a
    // page shown, widenedSince below is the same rule (register 713)
    if (pageNeed == 0 && !dockUserWidth && !dockAskedWidth && dockSeenWidth > 0
            && now > dockSeenWidth + slack && need < now - slack) {
        dockUserWidth = dockSeenWidth;
        dockWidenedTo = now;
    }
    // Widened already by the layout, or to be: the user's width is the one
    // the dock had before the need grew -- the width it had when last seen
    // with nothing widened, or, failing that, its width before this change.
    // With a dialog's page shown, a dock wider than the user's width is a
    // widened one whatever the page needs now: no drag made it (that makes
    // the width the user's, eventFilter()), the main window's layout did, for
    // a least width the page had for a moment (register 713)
    const bool widenedSince = pageNeed > 0 && dockSeenWidth > 0 && now > dockSeenWidth + slack;
    // A page that needs more than the user's width, by however little, is
    // what made the dock wider, not the layout's rounding: the few pixels of a
    // panel just wider than the dock are given back too (register 945: a FEM
    // result, 292 -> 300, and 300 kept)
    const bool widenedByPage = pageNeed > 0 && dockSeenWidth > 0 && need > dockSeenWidth
        && now > dockSeenWidth;
    if (!dockUserWidth && (need >= now - slack || widenedSince || widenedByPage)) {
        const int user = dockSeenWidth > 0 ? dockSeenWidth : before;
        if (user > 0 && (widenedByPage || user < std::max(need, now) - slack)) {
            dockUserWidth = user;
            dockWidenedTo = std::max(need, now);
        }
    }
    // nothing widened, none asked and room to spare: the width is the user's
    if (!dockUserWidth && !dockAskedWidth && need < now - slack)
        dockSeenWidth = now;
    if (need > now) {
        if (!dockUserWidth)
            dockUserWidth = now;
        dockWidenedTo = need;
        ask(need);
    }
    else if (dockUserWidth) {
        // back toward the user's width, as far as the need lets it
        const int back = std::max(dockUserWidth, need);
        if (back < now)
            ask(back);
        if (back <= dockUserWidth) {
            // back at the user's width: the width the next widening returns to
            dockSeenWidth = dockUserWidth;
            dockUserWidth = 0;
            dockWidenedTo = 0;
        }
        else
            dockWidenedTo = back;
    }
}

QSize TaskView::minimumSizeHint() const
{
    QSize ms = inherited::minimumSizeHint();
    // As wide as the page shown needs (registers 480, 501): its scroll
    // area's fixed least width alone was 200 whatever the panel held, and a
    // panel's labels and buttons were cut at that
    ms.setWidth(std::max(ms.width(), contentWidth()));
    return ms;
}

void TaskView::slotActiveDocument(const App::Document& doc)
{
    Q_UNUSED(doc); 
    if (watchersShown())
        updateWatcher();
}

void TaskView::slotDeletedDocument()
{
    if (watchersShown())
        updateWatcher();
}

void TaskView::slotActivateView(const Gui::MDIView *view)
{
    Q_UNUSED(view);
    showForActiveView();
    // A watcher may want a 3D view (TaskWatcher::setNeeds3DView)
    if (watchersShown())
        updateWatcher();
    // A view that went without being closed leaves its dialog to nobody,
    // and while only one dialog may be open nothing else could be shown.
    // Not from here: this is in the middle of an activation.
    for (const TaskInfo &info : taskInfos) {
        if (!info.owner.isNull() && !info.owner.isValid()) {
            // NOLINTNEXTLINE
            QTimer::singleShot(0, this, &TaskView::closeOrphans);
            break;
        }
    }
}

void TaskView::closeLost(TaskDialog *dlg)
{
    // Its answer may throw: an object it asks for may be the one deleted
    // (closeWithoutObject()). And this is reached from the destructor of the
    // view that owned it -- a served client's mirror, when the client drops
    // -- where an exception is std::terminate, for every client the process
    // serves. Said, and the dialog closed all the same.
    try {
        if (dlg->isAutoCloseOnClosedView())
            dlg->autoClosedOnClosedView();
        else
            reject(dlg);
    }
    catch (Base::Exception &e) {
        e.reportException();
    }
    catch (std::exception &e) {
        Base::Console().Error("Closing a task dialog whose view or object is gone: %s\n", e.what());
    }
    catch (...) {
        Base::Console().Error("Closing a task dialog whose view or object is gone: unknown exception\n");
    }
    // Whatever it answered: there is nobody left to answer it
    if (infoOf(dlg))
        removeDialog(dlg);
}

void TaskView::closeOrphans()
{
    // By the dialogs' own pointers: removing one takes its entry out
    std::vector<TaskDialog*> lost;
    for (const TaskInfo &info : taskInfos) {
        if (!info.owner.isNull() && !info.owner.isValid())
            lost.push_back(info.ActiveDialog);
    }
    for (TaskDialog *dlg : lost) {
        if (infoOf(dlg))
            closeLost(dlg);
    }
}

void TaskView::slotDeletedObject(const App::DocumentObject &obj)
{
    // Not from here: this is in the middle of the deletion, and an object
    // may be made anew under its name in the same event
    for (const TaskInfo &info : taskInfos) {
        if (info.ActiveDialog && info.ActiveDialog->standsOn(obj)) {
            // NOLINTNEXTLINE
            QTimer::singleShot(0, this, &TaskView::closeWithoutObject);
            break;
        }
    }
}

void TaskView::closeWithoutObject()
{
    // By the dialogs' own pointers: removing one takes its entry out
    std::vector<TaskDialog*> lost;
    for (const TaskInfo &info : taskInfos) {
        if (info.ActiveDialog && info.ActiveDialog->lacksObject())
            lost.push_back(info.ActiveDialog);
    }
    for (TaskDialog *dlg : lost) {
        if (!infoOf(dlg))
            continue;
        // As its own view, which need not be the active one
        std::optional<ViewerScope> scope;
        if (ViewerContext *context = dlg->owner().context())
            scope.emplace(context);
        closeLost(dlg);
    }
}

void TaskView::ownerClosed(const TaskOwner &owner)
{
    if (owner.isNull())
        return;
    std::vector<TaskDialog*> lost;
    for (const TaskInfo &info : taskInfos) {
        if (info.owner == owner)
            lost.push_back(info.ActiveDialog);
    }
    if (lost.empty())
        return;
    // As the going view: what a dialog does on its way out -- to the
    // selection above all -- is that view's business, and it need not be
    // the active one.
    std::optional<ViewerScope> scope;
    if (ViewerContext *context = owner.context())
        scope.emplace(context);
    for (TaskDialog *dlg : lost) {
        if (infoOf(dlg))
            closeLost(dlg);
    }
}

void TaskView::slotViewClosed(const Gui::MDIView *view)
{
    ownerClosed(TaskOwner(const_cast<Gui::MDIView*>(view)));
}

void TaskView::slotResetEdit(const Gui::ViewProviderDocumentObject &vp)
{
    // The dialog of the EDIT's view, which need not be the active one. A
    // dialog nobody owns goes by the document it names.
    Gui::Document *gdoc = vp.getDocument();
    if (!gdoc)
        return;
    ViewerContext *editing = gdoc->editingViewerOf(&vp);
    const TaskOwner owner(editing ? editing : gdoc->editingViewer());
    const std::string name = gdoc->getDocument()->getName();
    std::vector<TaskDialog*> closing;
    for (const TaskInfo &info : taskInfos) {
        TaskDialog *dlg = info.ActiveDialog;
        if (!dlg->isAutoCloseOnResetEdit())
            continue;
        if (info.owner.isNull() ? (dlg->getDocumentName().empty() || dlg->getDocumentName() == name)
                                : info.owner == owner)
            closing.push_back(dlg);
    }
    for (TaskDialog *dlg : closing) {
        if (!infoOf(dlg))
            continue;
        dlg->autoClosedOnResetEdit();
        if (infoOf(dlg))
            removeDialog(dlg);
    }
}

void TaskView::slotDeleteDocument(const Gui::Document &gdoc)
{
    const std::string name = gdoc.getDocument()->getName();
    std::vector<TaskDialog*> closing;
    for (const TaskInfo &info : taskInfos) {
        TaskDialog *dlg = info.ActiveDialog;
        if (dlg->isAutoCloseOnDeletedDocument()
                && (dlg->getDocumentName() == name || info.owner.document() == &gdoc))
            closing.push_back(dlg);
    }
    for (TaskDialog *dlg : closing) {
        if (!infoOf(dlg))
            continue;
        dlg->autoClosedOnDeletedDocument();
        if (infoOf(dlg))
            removeDialog(dlg);
    }
}

void TaskView::transactionChange()
{
    // By the dialogs' own pointers: removing one takes its entry out
    std::vector<TaskDialog*> closing;
    for (const TaskInfo &info : taskInfos) {
        if (info.ActiveDialog && info.ActiveDialog->isAutoCloseOnTransactionChange())
            closing.push_back(info.ActiveDialog);
    }
    for (TaskDialog *dlg : closing) {
        if (!infoOf(dlg))
            continue;
        dlg->autoClosedOnTransactionChange();
        removeDialog(dlg);
    }

    if (watchersShown())
        updateWatcher();
}

void TaskView::slotUndoDocument(const App::Document&)
{
    transactionChange();
}

void TaskView::slotRedoDocument(const App::Document&)
{
    transactionChange();
}

/// @cond DOXERR
void TaskView::OnChange(Gui::SelectionSingleton::SubjectType &rCaller,
                        Gui::SelectionSingleton::MessageType Reason)
{
    Q_UNUSED(rCaller); 
    std::string temp;

    if (Reason.Type == SelectionChanges::AddSelection ||
        Reason.Type == SelectionChanges::ClrSelection || 
        Reason.Type == SelectionChanges::SetSelection ||
        Reason.Type == SelectionChanges::RmvSelection) {

        if (watchersShown())
            updateWatcher();
    }

}
/// @endcond

TaskInfo *TaskView::infoOf(const TaskDialog *dlg)
{
    for (TaskInfo &info : taskInfos) {
        if (info.ActiveDialog == dlg)
            return &info;
    }
    return nullptr;
}

TaskInfo *TaskView::currentTaskInfo()
{
    QWidget *shown = stack->currentWidget();
    for (TaskInfo &info : taskInfos) {
        if (info.page == shown)
            return &info;
    }
    return nullptr;
}

const TaskInfo *TaskView::currentTaskInfo() const
{
    return const_cast<TaskView*>(this)->currentTaskInfo();
}

TaskInfo *TaskView::theTaskInfo()
{
    if (TaskInfo *info = currentTaskInfo())
        return info;
    // None in the stack: the one the view being worked in calls for,
    // whose page may be in that view
    if (TaskInfo *info = infoFor(activeOwner()))
        return info;
    return taskInfos.empty() ? nullptr : &taskInfos.front();
}

TaskDialog *TaskView::dialog(const TaskOwner &owner) const
{
    for (const TaskInfo &info : taskInfos) {
        if (info.owner == owner)
            return info.ActiveDialog;
    }
    return nullptr;
}

QSint::ActionPanel *TaskView::shownPanel() const
{
    if (const TaskInfo *info = currentTaskInfo())
        return info->page->panel;
    return taskPanel;
}

bool TaskView::watchersShown() const
{
    return stack->currentWidget() == scrollarea;
}

bool TaskView::showsFor(const TaskInfo &info, const TaskOwner &view)
{
    if (info.owner.isNull() || info.owner == view)
        return true;
    // An edit every view of its document takes part in is every one of
    // those views' own, and so is its panel (PerViewEdit off): asked of
    // the session, which was told when it began who it is for.
    ViewerContext *its = info.owner.context();
    ViewerContext *that = view.context();
    if (!its || !that || !its->isEditingInitiator() || !that->isEditingViewProvider())
        return false;
    EditingRoot *root = its->editingRoot();
    return root && root->isShared() && that->editingRoot() == root;
}

TaskInfo *TaskView::infoFor(const TaskOwner &view)
{
    // Nobody's first: it shows over everything
    for (TaskInfo &info : taskInfos) {
        if (info.owner.isNull())
            return &info;
    }
    for (TaskInfo &info : taskInfos) {
        if (info.owner == view)
            return &info;
    }
    for (TaskInfo &info : taskInfos) {
        if (showsFor(info, view))
            return &info;
    }
    return nullptr;
}

void TaskView::placeContextualPanels(QSint::ActionPanel *to)
{
    // A panel is for the views of one document: shown while one of them
    // is the active view, kept out of sight otherwise.
    Gui::Document *gdoc = activeOwner().document();
    App::Document *doc = gdoc ? gdoc->getDocument() : nullptr;
    // They sit alongside whatever is shown, above it; on the watchers'
    // page below the line that says where the panels are.
    auto box = qobject_cast<QBoxLayout*>(to->layout());
    int at = (box && hint->parentWidget() == to) ? box->indexOf(hint) + 1 : 0;
    for (const ContextualPanel &entry : contextualPanels) {
        QWidget *panel = entry.widget;
        const bool here = !entry.doc || entry.doc == doc;
        QWidget *home = here ? static_cast<QWidget*>(to) : parking;
        if (panel->parentWidget() == home) {
            if (here)
                ++at;
            continue;
        }
        // A new parent hides a widget: one its owner had not hidden is
        // shown again where it lands.
        const bool hidden = panel->isHidden();
        if (auto from = qobject_cast<QSint::ActionPanel*>(panel->parentWidget()))
            from->removeWidget(panel);
        if (!here) {
            panel->setParent(parking);
            continue;
        }
        if (box)
            box->insertWidget(at++, panel);
        else
            to->addWidget(panel);
        // The page gives its boxes their look when a dialog comes and goes:
        // one put in between stayed in QSint's own, white text on white in a
        // dark look
        if (auto group = qobject_cast<QSint::ActionGroup*>(panel))
            group->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
        if (!hidden)
            panel->show();
    }
}

void TaskView::updateHint()
{
    // Made anew each time: a line for every dialog whose page is not the
    // one shown. They are read on the watchers' page only.
    while (QLayoutItem *item = hintRows->takeAt(0)) {
        if (QWidget *row = item->widget()) {
            row->hide();
            row->deleteLater();
        }
        delete item;
    }
    const TaskInfo *shown = currentTaskInfo();
    int rows = 0;
    for (const TaskInfo &info : taskInfos) {
        if (&info == shown)
            continue;
        // A panel in its view says where it is by being there, while the
        // view is in the tab that is shown
        if (info.host && inSight(info.host->view()))
            continue;
        ++rows;
        MDIView *view = info.owner.mdiView();
        if (!view) {
            // A view the main window cannot go to
            auto label = new QLabel(info.owner.isRemote()
                    ? tr("A remote client has a task panel open.")
                    : tr("A task panel is open for a view that is not in this window."), hint);
            label->setWordWrap(true);
            hintRows->addWidget(label);
            continue;
        }
        QString title = view->windowTitle();
        title.remove(QLatin1String("[*]"));
        auto button = new QPushButton(tr("Go to %1").arg(title), hint);
        button->setToolTip(tr("Make %1 the active view, and show its task panel").arg(title));
        // A long title is cut short rather than widening the dock
        button->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Fixed);
        const TaskOwner owner = info.owner;
        connect(button, &QPushButton::clicked, this, [owner] {
            MDIView *view = owner.mdiView();
            if (view && getMainWindow())
                getMainWindow()->setActiveWindow(view);
        });
        hintRows->addWidget(button);
    }
    if (hint->isHidden() == (rows > 0)) {
        hint->setVisible(rows > 0);
        triggerMinimumSizeHint();
    }
}

void TaskView::showPage(TaskInfo *info)
{
    // A page that is in its view is not this task view's to show: the
    // watchers keep the Tasks tab (docs/TaskPanelPerView.md sec 5.2).
    // Nor is one that is on its way between the two -- asked for while
    // its host is being made, or let go, by something that came up in
    // the middle of that: the stack cannot show what it does not hold.
    if (info && (info->host || stack->indexOf(info->page) < 0))
        info = nullptr;
    QWidget *page = info ? static_cast<QWidget*>(info->page) : scrollarea;
    QSint::ActionPanel *panel = info ? static_cast<QSint::ActionPanel*>(info->page->panel)
                                     : taskPanel;
    if (stack->currentWidget() != page) {
        // The watchers are on their page only while it is the one shown,
        // as they were in the one shared panel only while no dialog was
        if (watchersShown())
            removeTaskWatcher();
        placeContextualPanels(panel);
        stack->setCurrentWidget(page);
        if (!info) {
            taskPanel->removeStretch();
            // put the watcher back in control
            addTaskWatcher();
        }
        Q_EMIT shownDialogChanged(info != nullptr);
        Control().signalDialogActivated(info ? info->owner : TaskOwner());
    }
    else {
        // The same page, for a view of another document perhaps
        placeContextualPanels(panel);
    }
    updateHint();
    if (info && !info->raised) {
        info->raised = true;
        Q_EMIT dialogShown();
    }
}

void TaskView::syncActivation()
{
    // A dialog is active while it is the one the view being worked in
    // calls for -- which in the Tasks tab is while its page is the one
    // shown, and in a view is whatever is drawn where: activation follows
    // the view, not the place (docs/TaskPanelPerView.md sec 4.3). A
    // client's is active from open() to closed(): its view is the only
    // one its client has.
    // By the dialogs' own pointers, and looked up again each time: what a
    // dialog does when it is told may close one.
    const TaskInfo *shownInfo = infoFor(activeOwner());
    const TaskDialog *shown = shownInfo ? shownInfo->ActiveDialog : nullptr;
    std::vector<TaskDialog*> ending, starting;
    for (const TaskInfo &info : taskInfos) {
        const bool wanted = info.opened && (info.ActiveDialog == shown || info.owner.isRemote());
        if (info.active && !wanted)
            ending.push_back(info.ActiveDialog);
        else if (!info.active && wanted)
            starting.push_back(info.ActiveDialog);
    }
    for (TaskDialog *dlg : ending) {
        TaskInfo *info = infoOf(dlg);
        if (info && info->active) {
            info->active = false;
            dlg->deactivate();
        }
    }
    for (TaskDialog *dlg : starting) {
        TaskInfo *info = infoOf(dlg);
        if (info && !info->active) {
            info->active = true;
            dlg->activate();
        }
    }
}

void TaskView::setShownTaskInfo(TaskInfo *info)
{
    showPage(info);
    syncActivation();
}

void TaskView::showForActiveView()
{
    setShownTaskInfo(infoFor(activeOwner()));
}

void TaskView::slotChangedView(const Gui::BaseView &view, const App::Property &prop)
{
    if (!TaskPlacement::isProperty(prop))
        return;
    auto mdi = dynamic_cast<const MDIView*>(&view);
    if (!mdi)
        return;
    // The panel of THAT view, and of no other (sec 15.1)
    bool moved = false;
    for (TaskInfo &info : taskInfos) {
        if (info.owner.mdiView() != mdi)
            continue;
        const bool inView = TaskPlacement::inView(mdi);
        if (inView != info.inView) {
            info.inView = inView;
            moved = true;
        }
        else if (info.host) {
            info.host->placementChanged();
        }
    }
    if (moved) {
        applyHosting();
        Control().signalHostChanged();
    }
}

void TaskView::followPlacement()
{
    for (TaskInfo &info : taskInfos) {
        if (MDIView *view = info.owner.mdiView())
            info.inView = TaskPlacement::inView(view);
    }
    applyHosting();
    Control().signalHostChanged();
}

void TaskView::sendShownToView()
{
    TaskInfo *info = currentTaskInfo();
    MDIView *view = info ? info->owner.mdiView() : nullptr;
    if (view)
        TaskPlacement::setPlace(view, TaskPlacement::Place::InView);
}

bool TaskView::canSendShownToView() const
{
    const TaskInfo *info = currentTaskInfo();
    return info && info->owner.mdiView();
}

TaskPanelHost *TaskView::hostOf(const TaskDialog *dlg) const
{
    for (const TaskInfo &info : taskInfos) {
        if (info.ActiveDialog == dlg)
            return info.host;
    }
    return nullptr;
}

void TaskView::placePage(TaskInfo &info)
{
    // In its view while that view's place said so (TaskInfo::inView) and
    // the view is one of this window's. A served client's view has no
    // widget to stand in, and a dialog nobody owns is shown over
    // everything: both stay here.
    MDIView *view = info.inView ? info.owner.mdiView() : nullptr;
    if (view) {
        if (info.host && info.host->view() == view)
            return;
        if (stack->indexOf(info.page) >= 0) {
            // The watchers get their page back before this one leaves
            if (stack->currentWidget() == info.page)
                showPage(nullptr);
            stack->removeWidget(info.page);
        }
        if (TaskPanelHost *old = info.host) {
            info.host = nullptr;
            old->release();
        }
        auto host = new TaskPanelHost(this, view);
        host->setTitle(titleOf(info));
        host->setFillsHeight(info.ActiveDialog->needsFullSpace());
        host->setPage(info.page);
        info.host = host;
        return;
    }
    if (TaskPanelHost *host = info.host) {
        info.host = nullptr;
        host->release();
    }
    if (stack->indexOf(info.page) < 0) {
        // As narrow as the watchers' page may be now, as when it came up
        info.page->scrollarea->setMinimumWidth(scrollarea->minimumWidth());
        stack->addWidget(info.page);
    }
}

void TaskView::applyHosting()
{
    // Focus inside a page that moves is put back where it was
    QPointer<QWidget> focus = QApplication::focusWidget();
    bool focusMoves = false;
    bool lost = false;
    for (TaskInfo &info : taskInfos) {
        if (focus && info.page->isAncestorOf(focus))
            focusMoves = true;
        placePage(info);
        lost = lost || (!info.owner.isNull() && !info.owner.isValid());
    }
    // What the stack shows for the view being worked in. Which dialog is
    // the active one does not depend on where its page is, so nothing is
    // activated or deactivated by this.
    showForActiveView();
    if (focusMoves && focus && focus != QApplication::focusWidget())
        focus->setFocus();
    if (lost) {
        // NOLINTNEXTLINE
        QTimer::singleShot(0, this, &TaskView::closeOrphans);
    }
    triggerMinimumSizeHint();
    Q_EMIT taskUpdate();
}

void TaskView::hostGone(TaskPanelHost *host, TaskPage *page)
{
    // Out of the dying host at once, whoever it is
    page->setParent(parking);
    for (TaskInfo &info : taskInfos) {
        if (info.host == host)
            info.host = nullptr;
    }
    // Not from here: this is inside the destruction of whatever the host
    // stood in. The page goes into a host in the view's new place, or
    // back into the stack; a view that is gone takes its dialog with it.
    // NOLINTNEXTLINE
    QTimer::singleShot(0, this, &TaskView::applyHosting);
}

void TaskView::showDialog(TaskDialog *dlg)
{
    // if trying to open the same dialog twice nothing needs to be done,
    // but to bring it to the front as the first time
    if (TaskInfo *again = infoOf(dlg)) {
        if (currentTaskInfo() == again)
            Q_EMIT dialogShown();
        return;
    }
    takeUserWidth();

    // Every dialog has a page of its own. That only one may be open is
    // not decided here: ControlSingleton::exclusive().
    TaskInfo info;
    info.ActiveDialog = dlg;
    info.owner = dlg->owner();
    info.page = new TaskPage(stack);
    // A text that grows during the edit: the dock, or the overlay, follows
    connect(info.page->textFit, &TaskTextFit::changed, this, &TaskView::triggerMinimumSizeHint);
    // As narrow as the watchers' page may be now: the minimum the one
    // shared scroll area had when a dialog came up in it.
    info.page->scrollarea->setMinimumWidth(scrollarea->minimumWidth());
    TaskPanel *panel = info.page->panel;

    // first create the control element, set it up and wire it:
    info.ActiveCtrl = new TaskEditControl(info.page);
    info.ActiveCtrl->buttonBox->setStandardButtons(dlg->getStandardButtons());
    // What TaskDialogPy's accept() and reject() press
    TaskDialogAttorney::setButtonBox(dlg, info.ActiveCtrl->buttonBox);

    // clang-format off
    // make connection to the needed signals
    connect(info.ActiveCtrl->buttonBox, &QDialogButtonBox::accepted,
            this, [this, dlg] { accept(dlg); });
    connect(info.ActiveCtrl->buttonBox, &QDialogButtonBox::rejected,
            this, [this, dlg] { reject(dlg); });
    connect(info.ActiveCtrl->buttonBox, &QDialogButtonBox::helpRequested,
            this, [this, dlg] { helpRequested(dlg); });
    connect(info.ActiveCtrl->buttonBox, &QDialogButtonBox::clicked,
            this, [this, dlg](QAbstractButton *button) { clicked(button, dlg); });
    // clang-format on

    info.contents = dlg->getDialogContent();

    if (ViewParams::getTaskNoWheelFocus()) {
        // Since task dialog contains mlutiple panels which often require
        // scrolling up and down to access. Using wheel focus in any input
        // field may cause accidental change of value while scrolling.
        for (auto widget : info.contents) {
            for(auto child : widget->findChildren<QWidget*>()) {
                
                if (child->focusPolicy() == Qt::WheelFocus
                        && !qobject_cast<QAbstractItemView*>(child))
                {
                    child->setFocusPolicy(Qt::StrongFocus);
                    // It's not enough for some widget. We must use a eventFilter
                    // to actively filter out wheel event if not in focus.
                    child->installEventFilter(this);
                }
            }
        }
    }

    Control().signalShowDialog(info.page, info.contents, dlg->owner());

    // give to task dialog to customize the button box
    dlg->modifyStandardButtons(info.ActiveCtrl->buttonBox);

    if (ViewParams::getStickyTaskControl() && parentWidget()) {
        if (dlg->buttonPosition() == TaskDialog::North)
            info.page->layout->insertWidget(0, info.ActiveCtrl);
        else
            info.page->layout->addWidget(info.ActiveCtrl);
        for (auto widget : info.contents)
            panel->addWidget(widget);
    }
    else if (dlg->buttonPosition() == TaskDialog::North) {
        panel->addWidget(info.ActiveCtrl);
        for (auto widget : info.contents)
            panel->addWidget(widget);
    }
    else {
        for (auto widget : info.contents)
            panel->addWidget(widget);
        panel->addWidget(info.ActiveCtrl);
    }

    panel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());

    if (!dlg->needsFullSpace())
        panel->addStretch();

    // Shown at once when its view is the one being worked in. Otherwise
    // its page waits for that view, and the watchers' page says where it
    // is (docs/TaskPanelPerView.md sec 5.1).
    TaskPage *page = info.page;
    // Where its view's panels go, as things are now: the view's own place,
    // else the preference (sec 15.3). It stays there until that view says
    // otherwise.
    if (MDIView *view = info.owner.mdiView())
        info.inView = TaskPlacement::inView(view);
    // Before it is shown: a width asked for a moment only is one the dock takes
    // at once, past the edge of the window, whose layout does not know of it
    // and leaves it there
    for (QWidget *widget : info.contents) {
        for (QWidget *child : widget->findChildren<QWidget*>())
            child->ensurePolished();
        TaskTextFit::fit(widget);
    }
    TaskTextFit::fitButtons(info.ActiveCtrl->buttonBox);
    taskInfos.push_back(std::move(info));
    // In the stack, or in its view (docs/TaskPanelPerView.md sec 5.2)
    placePage(taskInfos.back());
    showPage(infoFor(activeOwner()));

    dlg->open();
    // Opened, then activated; open() may have closed it
    if (TaskInfo *opened = infoOf(dlg)) {
        opened->opened = true;
        syncActivation();
    }

    getMainWindow()->updateActions();

    Gui::LineEditStyle::setupChildren(page);
    // and once shown, with what its opening added and the fonts it is shown in
    // NOLINTNEXTLINE
    QTimer::singleShot(0, page, [this, dlg]() {
        // what is still in the page: a panel may have deleted one of its own
        if (const TaskInfo *shown = infoOf(dlg)) {
            // a style sheet gives them its own least width as they are shown
            TaskTextFit::fitButtons(shown->ActiveCtrl->buttonBox);
            const auto &contents = shown->contents;
            for (QWidget *box : shown->page->panel->findChildren<QWidget*>()) {
                if (std::find(contents.begin(), contents.end(), box) != contents.end())
                    TaskTextFit::fit(box);
            }
            // a dock made wider by the widths before it is laid out by these
            triggerMinimumSizeHint();
        }
    });
    triggerMinimumSizeHint();

    Q_EMIT taskUpdate();
}

bool TaskView::eventFilter(QObject *o, QEvent *ev)
{
    // The main window's own presses: a drag of a dock's edge, which the main
    // window handles itself. The dock's width changed between the press and
    // the release is the user's (register 501)
    if (watchedMainWindow && o == getMainWindow()) {
        // A small window takes a dock below its idle need, and large again it
        // gave none of it back: the next dialog did, at its close, and the 3D
        // view was narrower after it than before (register 954: 232 px, then
        // 291). A dragged dock is the user's, and a page's need is met as the
        // page changes
        if (ev->type() == QEvent::Resize && !dockDragged && !resizeFitPending) {
            resizeFitPending = true;
            QTimer::singleShot(100, this, [this]() {
                resizeFitPending = false;
                if (!dockDragged && contentWidth() == 0)
                    fitDock(0);
            });
        }
        if (ev->type() == QEvent::MouseButtonPress
                || ev->type() == QEvent::MouseButtonRelease) {
            QDockWidget *dock = nullptr;
            for (QWidget *w = parentWidget(); w && !dock; w = w->parentWidget())
                dock = qobject_cast<QDockWidget*>(w);
            if (ev->type() == QEvent::MouseButtonPress)
                dockPressWidth = dock ? dock->width() : -1;
            else if (dock && dockPressWidth >= 0) {
                // judged once the main window has handled the release: a
                // drag not drawn as it goes lands then
                const int pressed = dockPressWidth;
                QPointer<QDockWidget> watched(dock);
                QTimer::singleShot(0, this, [this, watched, pressed]() {
                    if (!watched || watched->width() == pressed)
                        return;
                    FC_LOG("dock dragged " << pressed << " -> " << watched->width());
                    dockDragged = true;
                    MainWindowParams::setTaskDockDragged(true);
                    if (dockOwnWidth) {
                        dockOwnWidth = 0;
                        MainWindowParams::setTaskDockOwnWidth(0);
                    }
                    dockAskedWidth = 0;
                    dockUserWidth = 0;
                    dockWidenedTo = 0;
                    dockSeenWidth = watched->width();
                });
                dockPressWidth = -1;
            }
            else
                dockPressWidth = -1;
        }
        return false;
    }
    if (o->isWidgetType()) {
        auto widget = static_cast<QWidget*>(o);
        switch(ev->type()) {
        case QEvent::Wheel:
            if (!widget->hasFocus()) {
                ev->setAccepted(false);
                return true;
            }
            break;
        case QEvent::FocusIn:
            widget->setFocusPolicy(Qt::WheelFocus);
            break;
        case QEvent::FocusOut:
            widget->setFocusPolicy(Qt::StrongFocus);
            break;
        default:
            break;
        }
    }
    return QWidget::eventFilter(o, ev);
}

void TaskView::removeDialog(void)
{
    TaskInfo *info = theTaskInfo();
    removeDialog(info ? info->ActiveDialog : nullptr);
}

void TaskView::removeDialog(TaskDialog *dlg)
{
    getMainWindow()->updateActions();

    TaskInfo *info = dlg ? infoOf(dlg) : nullptr;
    if (info && info->ActiveCtrl) {
        info->page->panel->removeWidget(info->ActiveCtrl);
        delete info->ActiveCtrl;
        info->ActiveCtrl = nullptr;
    }

    TaskDialog* remove = nullptr;
    TaskPage *page = nullptr;
    if (info) {
        // See 'accept' and 'reject'
        if (dlg->property("taskview_accept_or_reject").isNull()) {
            // Its last activation ends before it is told it is closed
            if (info->active) {
                info->active = false;
                dlg->deactivate();
                info = infoOf(dlg);
            }
        }
        else {
            dlg->setProperty("taskview_remove_dialog", true);
            info = nullptr;
        }
    }

    bool wasShown = false;
    if (info) {
        Control().signalRemoveDialog(info->page, info->contents, dlg->owner());
        for (auto widget : info->contents)
            info->page->panel->removeWidget(widget);
        remove = dlg;
        page = info->page;
        wasShown = info->raised;
        TaskPanelHost *host = info->host;
        taskInfos.erase(taskInfos.begin() + (info - taskInfos.data()));
        if (host) {
            // The page comes out of its view before the host goes: it
            // waits here for the dialog, which owns what is in it
            if (host->release() == page)
                page->setParent(parking);
        }
        // What the active view calls for comes up: another dialog's page,
        // else the watchers', which get their place back with it
        showForActiveView();
        stack->removeWidget(page);
        page->hide();
    }

    if (remove) {
        // The page goes when the dialog has: the dialog owns its content
        // widgets and deletes them, and until then they are the page's
        // children as they were the one shared panel's.
        connect(remove, &QObject::destroyed, page, &QObject::deleteLater);
        remove->closed();
        TaskDialogAttorney::endGates(remove);
        if (wasShown && watchersShown())
            Q_EMIT shownDialogClosed();
        remove->emitDestructionSignal();
        // Out of the window before anything in it is deleted. A widget being
        // deleted leaves a gap in its parent until the rest has gone too, and
        // a search through the main window that something in the panel sets off
        // as it goes -- by a command, a line printed, a signal -- would meet it
        // (registers 1212, 1236). Hidden above, so it is no window of its own.
        // With a style sheet Qt styles all in it anew for that, 40 ms for the
        // 350 widgets of a Pad's panel. Should a very large panel make that
        // felt, its page may stay in, where the panel ends its work in closed()
        page->setParent(nullptr);
        if (getMainWindow()->isClosingAll())
            delete remove;
        else
            remove->deleteLater();
    }

    triggerMinimumSizeHint();
}

void TaskView::updateWatcher(void)
{
    this->timer->start(200);
}

void TaskView::onUpdateWatcher(void)
{
    if (!watchersShown())
        return;

    if (ActiveWatcher.empty()) {
        auto panel = Gui::Control().taskPanel();
        if (panel && panel->ActiveWatcher.size())
            takeTaskWatcher(panel);
    }
    this->timer->stop();

    // In case a child of the TaskView has the focus and get hidden we have
    // to make sure to set the focus on a widget that won't be hidden or
    // deleted because otherwise Qt may forward the focus via focusNextPrevChild()
    // to the mdi area which may switch to another mdi view which is not an
    // acceptable behaviour.
    QWidget *fw = QApplication::focusWidget();
    if (!fw)
        this->setFocus();
    QPointer<QWidget> fwp = fw;
    while (fw &&  !fw->isWindow()) {
        if (fw == this) {
            this->setFocus();
            break;
        }
        fw = fw->parentWidget();
    }

    // The active view: a container (a split view) answers with its focused
    // view (MainWindow::setActiveWindow)
    const bool in3DView =
        dynamic_cast<View3DInventor*>(getMainWindow()->activeWindow()) != nullptr;

    // add all widgets for all watcher to the task view
    for (const auto & it : ActiveWatcher) {
        bool match = (in3DView || !it->getNeeds3DView()) && it->shouldShow();
        std::vector<QWidget*> &cont = it->getWatcherContent();
        for (auto & it2 : cont) {
            if (match)
                it2->show();
            else
                it2->hide();
        }
    }

    // In case the previous widget that had the focus is still visible
    // give it the focus back.
    if (fwp && fwp->isVisible())
        fwp->setFocus();

    triggerMinimumSizeHint();

    Q_EMIT taskUpdate();
}

void TaskView::addTaskWatcher(const std::vector<TaskWatcher*> &Watcher)
{
    // remove and delete the old set of TaskWatcher
    for (TaskWatcher* tw : ActiveWatcher) {
        // Not the boxes of commands: they hold this module's own buttons only,
        // and nothing of theirs runs as they are deleted. A workbench has many,
        // they go at each change of it, as at each edit of a sketch, and taken
        // out every widget in them is restyled (register 1244)
        if (!qobject_cast<TaskWatcherCommands*>(tw)) {
            for (QWidget* w : tw->getWatcherContent())
                takeOut(w);
        }
        tw->deleteLater();
    }

    ActiveWatcher = Watcher;
    if (watchersShown())
        addTaskWatcher();
}

void TaskView::takeOut(QWidget *widget)
{
    // With the task view itself its content goes as its children do: on its
    // own it would be left to the end of the program
    if (!widget || goingAway)
        return;
    // The keyboard stays here: hidden with it inside, Qt would hand it on, to
    // another view maybe (see removeTaskWatcher())
    QWidget *focus = QApplication::focusWidget();
    if (focus && (focus == widget || widget->isAncestorOf(focus)))
        this->setFocus();
    // Hidden first, so that it is no window of its own
    widget->hide();
    if (auto in = qobject_cast<QSint::ActionPanel*>(widget->parentWidget()))
        in->removeWidget(widget);
    widget->setParent(nullptr);
}

void TaskView::takeTaskWatcher(TaskView *other)
{
    clearTaskWatcher();
    ActiveWatcher.swap(other->ActiveWatcher);
    other->clearTaskWatcher();
    if (watchersShown())
        addTaskWatcher();
}

void TaskView::clearTaskWatcher()
{
    std::vector<TaskWatcher*> watcher;
    removeTaskWatcher();
    // make sure to delete the old watchers
    addTaskWatcher(watcher);
}

void TaskView::addTaskWatcher()
{
    // add all widgets for all watcher to the task view
    for (TaskWatcher* tw : ActiveWatcher) {
        std::vector<QWidget*> &cont = tw->getWatcherContent();
        for (QWidget* w : cont) {
            taskPanel->addWidget(w);
        }
    }

    if (!ActiveWatcher.empty())
        taskPanel->addStretch();
    updateWatcher();

#if QT_VERSION >= QT_VERSION_CHECK(5, 12, 0)
    // Workaround to avoid a crash in Qt. See also
    // https://forum.freecad.org/viewtopic.php?f=8&t=39187
    //
    // Notify the button box about a style change so that it can
    // safely delete the style animation of its push buttons.
    auto box = taskPanel->findChild<QDialogButtonBox*>();
    if (box) {
        QEvent event(QEvent::StyleChange);
        QApplication::sendEvent(box, &event);
    }
#endif

    taskPanel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
}

void TaskView::removeTaskWatcher()
{
    // In case a child of the TaskView has the focus and get hidden we have
    // to make sure that set the focus on a widget that won't be hidden or
    // deleted because otherwise Qt may forward the focus via focusNextPrevChild()
    // to the mdi area which may switch to another mdi view which is not an
    // acceptable behaviour.
    QWidget *fw = QApplication::focusWidget();
    if (!fw)
        this->setFocus();
    while (fw &&  !fw->isWindow()) {
        if (fw == this) {
            this->setFocus();
            break;
        }
        fw = fw->parentWidget();
    }

    // remove all widgets
    for (TaskWatcher* tw : ActiveWatcher) {
        std::vector<QWidget*> &cont = tw->getWatcherContent();
        for (QWidget* w : cont) {
            w->hide();
            taskPanel->removeWidget(w);
        }
    }

    taskPanel->removeStretch();
}

void TaskView::accept()
{
    TaskInfo *info = theTaskInfo();
    accept(info ? info->ActiveDialog : nullptr);
}

void TaskView::accept(TaskDialog *dlg)
{
    if (!dlg || !infoOf(dlg)) { // Protect against segfaults due to out-of-order deletions
        Base::Console().Warning("ActiveDialog was null in call to TaskView::accept()\n");
        return;
    }

    // Make sure that if 'accept' calls 'closeDialog' the deletion is postponed until
    // the dialog leaves the 'accept' method
    dlg->setProperty("taskview_accept_or_reject", true);
    bool success = false;
    try {
        success = dlg->accept();
    }
    catch (...) {
        // left set, a removal after the throw would only be noted
        dlg->setProperty("taskview_accept_or_reject", QVariant());
        throw;
    }
    dlg->setProperty("taskview_accept_or_reject", QVariant());
    if (success || dlg->property("taskview_remove_dialog").isValid())
        removeDialog(dlg);
}

void TaskView::reject()
{
    TaskInfo *info = theTaskInfo();
    reject(info ? info->ActiveDialog : nullptr);
}

void TaskView::reject(TaskDialog *dlg)
{
    if (!dlg || !infoOf(dlg)) { // Protect against segfaults due to out-of-order deletions
        Base::Console().Warning("ActiveDialog was null in call to TaskView::reject()\n");
        return;
    }

    // Make sure that if 'reject' calls 'closeDialog' the deletion is postponed until
    // the dialog leaves the 'reject' method
    dlg->setProperty("taskview_accept_or_reject", true);
    bool success = false;
    try {
        // What the panel takes back can be redone
        App::CancelledStepsKept kept;
        success = dlg->reject();
    }
    catch (...) {
        // left set, a removal after the throw would only be noted
        dlg->setProperty("taskview_accept_or_reject", QVariant());
        throw;
    }
    dlg->setProperty("taskview_accept_or_reject", QVariant());
    if (success || dlg->property("taskview_remove_dialog").isValid())
        removeDialog(dlg);
}

void TaskView::helpRequested(TaskDialog *dlg)
{
    if (infoOf(dlg))
        dlg->helpRequested();
}

void TaskView::clicked(QAbstractButton *button, TaskDialog *dlg)
{
    TaskInfo *info = infoOf(dlg);
    if (!info || !info->ActiveCtrl)
        return;
    int id = info->ActiveCtrl->buttonBox->standardButton(button);
    dlg->clicked(id);
}

QAbstractButton *TaskView::endButton(const TaskDialog *dlg, bool keep)
{
    TaskInfo *info = infoOf(dlg);
    QDialogButtonBox *box = info && info->ActiveCtrl ? info->ActiveCtrl->standardButtons()
                                                     : nullptr;
    if (!box)
        return nullptr;
    for (QAbstractButton *button : box->buttons()) {
        if (button->isHidden())
            continue;
        const auto role = box->buttonRole(button);
        if (keep) {
            if (role == QDialogButtonBox::AcceptRole || role == QDialogButtonBox::YesRole)
                return button;
        }
        else if ((role == QDialogButtonBox::RejectRole
                  && box->standardButton(button) != QDialogButtonBox::Close)
                 || role == QDialogButtonBox::NoRole) {
            return button;
        }
    }
    return nullptr;
}

void TaskView::clearActionStyle()
{
    static_cast<QSint::FreeCADPanelScheme*>(QSint::FreeCADPanelScheme::defaultScheme())->clearActionStyle();
    taskPanel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
}

void TaskView::restoreActionStyle()
{
    static_cast<QSint::FreeCADPanelScheme*>(QSint::FreeCADPanelScheme::defaultScheme())->restoreActionStyle();
    taskPanel->setScheme(QSint::FreeCADPanelScheme::defaultScheme());
}

void TaskView::addContextualPanel(QWidget* panel, App::Document* doc)
{
    if (!panel)
        return;
    for (const ContextualPanel &entry : contextualPanels) {
        if (entry.widget == panel)
            return;
    }

    contextualPanels.push_back({panel, doc});
    placeContextualPanels(shownPanel());
    if (panel->parentWidget() != parking)
        panel->show();
    triggerMinimumSizeHint();
    Q_EMIT taskUpdate();
}

void TaskView::removeContextualPanel(QWidget* panel, App::Document* doc)
{
    (void)doc;
    auto it = std::find_if(contextualPanels.begin(), contextualPanels.end(),
            [panel](const ContextualPanel &entry) { return entry.widget == panel; });
    if (!panel || it == contextualPanels.end())
        return;

    contextualPanels.erase(it);
    takeOut(panel);
    panel->deleteLater();
    triggerMinimumSizeHint();
    Q_EMIT taskUpdate();
}

#include "moc_TaskView.cpp"
