/***************************************************************************
 *   Copyright (c) 2005 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
# include <QActionGroup>
# include <QApplication>
# include <QByteArray>
# include <QCheckBox>
# include <QClipboard>
# include <QCloseEvent>
# include <QContextMenuEvent>
# include <QDesktopServices>
# if QT_VERSION < QT_VERSION_CHECK(5, 14, 0)
#   include <QDesktopWidget>
# endif
# include <QDockWidget>
# include <QFontMetrics>
# include <QKeyEvent>
# include <QKeySequence>
# include <QLabel>
# include <QMdiSubWindow>
# include <QMenu>
# include <QOpenGLWidget>
# include <QMenuBar>
# include <QMessageBox>
# include <QMimeData>
# include <QPainter>
# include <QRegularExpression>
# include <QRegularExpressionMatch>
# include <QScreen>
# include <QSignalMapper>
# include <QStatusBar>
# include <QStyle>
# include <QThread>
# include <QTimer>
# include <QToolBar>
# include <QUrlQuery>
# include <QWhatsThis>
# include <QHBoxLayout>
# include <QPushButton>
#endif

#if defined(Q_OS_WIN) && QT_VERSION < QT_VERSION_CHECK(6,0,0)
# include <QtPlatformHeaders/QWindowsWindowFunctions>
#endif

#include <QWidgetAction>
#include <algorithm>

#include <boost/algorithm/string/predicate.hpp>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/DocumentObjectGroup.h>
#include <App/DocumentParams.h>
#include <Base/ConsoleObserver.h>
#include <Base/Parameter.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/Stream.h>
#include <Base/Tools.h>
#include <Base/UnitsApi.h>
#include <Base/QtTools.h>
#include <DAGView/DAGView.h>
#include <TaskView/TaskView.h>
#include <QSint/actionpanel/actionpanel.h>
#include <QSint/actionpanel/freecadscheme.h>

#include <customtitlebarkit/FoldableMenuBar.h>
#include <customtitlebarkit/MenuIntegration.h>

#include "MainWindow.h"
#include "BackgroundStop.h"
#include "Application.h"
#include "GuiApplication.h"
#include "MainWindowParams.h"
#include <App/UnitsParams.h>
#include "NotificationAreaParams.h"
#include "GeneralParams.h"
#include "InputHintWidget.h"
#include "Action.h"
#include "Assistant.h"
#include "BitmapFactory.h"
#include "ClipboardFormats.h"
#include "ComboView.h"
#include "Command.h"
#include "DockWindowManager.h"
#include "DownloadManager.h"
#include "EditEnd.h"
#include "FileDialog.h"
#include "MenuManager.h"
#include "OverlayWidgets.h"
#include "DlgDocumentPermissions.h"
#include "WorkerIndicator.h"
#include "NotificationArea.h"
#include "NotRestoredBox.h"
#include "OpenEdits.h"
#include "OverlayManager.h"
#include "ProgressBar.h"
#include "PropertyView.h"
#include "PythonConsole.h"
#include "ReportView.h"
#include "ReportViewParams.h"
#include "SelectionView.h"
#include "TransactionLogView.h"
#include "AnimationTimeline.h"
#include "Splashscreen.h"
#include "ToolBarManager.h"
#include "ToolBoxManager.h"
#include "Tree.h"
#include "WaitCursor.h"
#include "Widgets.h"
#include "WidgetFactory.h"
#include "WorkbenchManager.h"
#include "Workbench.h"

#include "DlgImportClash.h"
#include "MergeDocuments.h"
#include "ViewProviderExtern.h"
#include "ViewParams.h"
#include "Renderer/DeviceAdopt.h"

#include "SpaceballEvent.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewArea.h"
#include "ViewWorkbench.h"
#include "StrayFocus.h"
#include <App/SaveTrigger.h>
#include "DlgObjectSelection.h"
#include "Tools.h"
#include <App/Color.h>

FC_LOG_LEVEL_INIT("MainWindow",false,true,true)

#if defined(Q_OS_WIN32)
#define slots
#endif

using namespace Gui;
using namespace Gui::DockWnd;
using namespace std;


MainWindow* MainWindow::instance = nullptr;

namespace Gui {

/**
 * The CustomMessageEvent class is used to send messages as events in the methods
 * Error(), Warning() and Message() of the StatusBarObserver class to the main window
 * to display them on the status bar instead of printing them directly to the status bar.
 *
 * This makes the usage of StatusBarObserver thread-safe.
 * @author Werner Mayer
 */
class CustomMessageEvent : public QEvent
{
public:
    CustomMessageEvent(int t, const QString& s, int timeout=0)
      : QEvent(QEvent::User), _type(t), msg(s), _timeout(timeout)
    { }
    ~CustomMessageEvent() override = default;
    int type() const
    { return _type; }
    const QString& message() const
    { return msg; }
    int timeout() const
    { return _timeout; }
private:
    int _type;
    QString msg;
    int _timeout;
};

/**
 * The DimensionWidget class is aiming at providing a widget used in the status bar that will:
 *  - Allow application to display dimension information such as the viewportsize
 *  - Provide a popup menu allowing user to change the used unit schema (and update if changed elsewhere)
 */
class DimensionWidget : public QPushButton, WindowParameter
{
    Q_OBJECT

public:
    explicit DimensionWidget(QWidget* parent): QPushButton(parent), WindowParameter("Units")
    {
        setFlat(true);
        setText(qApp->translate("Gui::MainWindow", "Dimension"));
        setMinimumWidth(120);

        //create the action buttons
        auto* menu = new QMenu(this);
        auto* actionGrp = new QActionGroup(menu);
        int num = static_cast<int>(Base::UnitSystem::NumUnitSystemTypes);
        for (int i = 0; i < num; i++) {
            QAction* action = menu->addAction(QStringLiteral("UnitSchema%1").arg(i));
            actionGrp->addAction(action);
            action->setCheckable(true);
            action->setData(i);
        }
        QObject::connect(actionGrp, &QActionGroup::triggered, this, [this](QAction* action) {
            int userSchema = action->data().toInt();
            setUserSchema(userSchema);
            // Force PropertyEditor refresh until we find a better way.  Q_EMIT something?
            const auto views = getMainWindow()->findChildren<PropertyView*>();
            for(auto view : views) {
                bool show = view->showAll();
                view->setShowAll(!show);
                view->setShowAll(show);
            }
        } );
        setMenu(menu);
        retranslateUi();
        unitChanged();
        getWindowParameter()->Attach(this);
    }

    ~DimensionWidget() override
    {
        getWindowParameter()->Detach(this);
    }

    void OnChange(Base::Subject<const char*> &rCaller, const char * sReason) override
    {
        Q_UNUSED(rCaller)
        if (strcmp(sReason, "UserSchema") == 0 || strcmp(sReason, "IgnoreProjectSchema") == 0) {
            unitChanged();
        }
    }

    void changeEvent(QEvent *event) override
    {
        if (event->type() == QEvent::LanguageChange) {
            retranslateUi();
        }
        else {
            QPushButton::changeEvent(event);
        }
    }

    void setUserSchema(int userSchema)
    {
        App::Document* doc = App::GetApplication().getActiveDocument();
        if ( doc != nullptr ) {
            if (doc->UnitSystem.getValue() != userSchema )
                doc->UnitSystem.setValue(userSchema);
        } else
            getWindowParameter()->SetInt("UserSchema", userSchema);

        unitChanged();
        Base::UnitsApi::setSchema(static_cast<Base::UnitSystem>(userSchema));
        // Update the main window to show the unit change
        Gui::Application::Instance->onUpdate();
    }

private:
    void unitChanged()
    {
        ParameterGrp::handle hGrpu = App::GetApplication().GetParameterGroupByPath
        ("User parameter:BaseApp/Preferences/Units");
        bool ignore = hGrpu->GetBool("IgnoreProjectSchema",
                                     App::UnitsParams::defaultIgnoreProjectSchema());
        App::Document* doc = App::GetApplication().getActiveDocument();
        int userSchema = getWindowParameter()->GetInt("UserSchema", App::UnitsParams::defaultUserSchema());
        if ( doc != nullptr && ! ignore) {
            userSchema = doc->UnitSystem.getValue();
        }
        auto actions = menu()->actions();
        if(Q_UNLIKELY(userSchema < 0 || userSchema >= actions.size())) {
            userSchema = 0;
        }
        actions[userSchema]->setChecked(true);
    }

    void retranslateUi() {
        auto actions = menu()->actions();
        int maxSchema = static_cast<int>(Base::UnitSystem::NumUnitSystemTypes);
        assert(actions.size() <= maxSchema);
        for(int i = 0; i < maxSchema ; i++)
        {
            actions[i]->setText(QString::fromStdString(Base::UnitsApi::getDescription(static_cast<Base::UnitSystem>(i))));
        }
    }
};

// -------------------------------------
// Pimpl class
/// One widget registered through MainWindow::addStatusBarItem().
struct StatusBarItem
{
    StatusBarItemSpec spec;
    QPointer<QWidget> widget;
    bool enabled = true;  ///< The user's show/hide intent, not the current state.
    bool placed = false;  ///< Whether the status bar currently holds the widget.
};

struct MainWindowP
{
    DimensionWidget* sizeLabel;
    QLabel* actionLabel;
    InputHintWidget* hintLabel;
    /// What a tool says of its keys, and what the edit says of its end
    std::list<InputHint> toolHints;
    std::list<InputHint> editHints;
    void showAllHints();
    QTimer* actionTimer;
    // True while showMessage() or the action timer announce the action
    // label's text through QStatusBar::messageChanged, so that
    // statusMessageChanged() does not take it for Qt's own use of the bar.
    bool announcingAction = false;
    QTimer* statusTimer;
    QTimer* activityTimer;
    QTimer* visibleTimer;
    QTimer saveStateTimer;
    QTimer restoreStateTimer;
    QTimer titleBarTimer;
    QMdiArea* mdiArea;
    QPointer<MDIView> activeView;
    QSignalMapper* windowMapper;
    SplashScreen* splashscreen;
    StatusBarObserver* status;
    bool whatsthis;
    QString whatstext;
    Assistant* assistant;
    int currentStatusType = 100;
    QString currentStatusMessage;
    int actionUpdateDelay = 0;
    QMap<QString, QPointer<UrlHandler> > urlHandler;
    std::string hiddenDockWindows;
    int screen = -1;
    fastsignals::advanced_scoped_connection connParam;
    ParameterGrp::handle hGrp;
    /// Registered status-bar items, kept sorted by relayoutStatusBar().
    std::vector<StatusBarItem> statusBarItems;
    /// Where a persistent item's show/hide choice is remembered.
    ParameterGrp::handle hStatusBar;
    bool _restoring = false;
    /// The window's title bar is being swapped (setCustomTitleBar): the
    /// sub windows' activations on the way are not the user's
    bool _keepActiveView = false;
    bool _closingAll = false;
    QTime _showNormal;
    /// Set while the title bar is being switched on a window that was
    /// maximized, see MainWindow::applyTitleBarParams().
    bool titleBarRemaximize = false;

    /// The button the title bar's menu folds behind. Outlives every switch
    /// between the two title bars, so it is built once and handed back.
    QPointer<QPushButton> titleBarLogo;

    /*! The top-level menu the keyboard was last on, and the bar that was
     * watched to learn it. Coming back to the menu bar comes back to where it
     * was left rather than to File -- the same courtesy a dialog does by
     * remembering its last tab. Both are weak: a workbench swap replaces the
     * whole row, and the menu that was there is then gone.
     */
    QPointer<QMenuBar> watchedMenuBar;
    QPointer<QAction> lastMenuBarAction;

    QString overrideIcons;

    bool hasOverrideIcons = false;
    QString overrideExtraIcons;
    bool hasOverrideExtraIcons = false;

    void restoreWindowState(const QByteArray &);
    void applyOverrideIcons(const QStringList &icons);
};

void MainWindowP::showAllHints()
{
    if (toolHints.empty() || editHints.empty()) {
        hintLabel->showHints(toolHints.empty() ? editHints : toolHints);
        return;
    }
    std::list<InputHint> all = toolHints;
    all.insert(all.end(), editHints.begin(), editHints.end());
    hintLabel->showHints(all);
    // The label is as wide as its text, and the status bar no narrower than
    // the label: the edit's go where the two would take most of it
    QWidget* bar = hintLabel->parentWidget();
    if (bar && hintLabel->sizeHint().width() * 5 > bar->width() * 3) {
        hintLabel->showHints(toolHints);
    }
}

class MDITabbar : public QTabBar
{
public:
    explicit MDITabbar( QWidget * parent = nullptr ) : QTabBar(parent)
    {
        menu = new QMenu(this);
        setDrawBase(false);
        setSizePolicy(QSizePolicy::Maximum, QSizePolicy::Fixed);
    }

    ~MDITabbar() override
    {
        delete menu;
    }

protected:
    void contextMenuEvent ( QContextMenuEvent * e ) override
    {
        menu->clear();
        CommandManager& cMgr = Application::Instance->commandManager();
        if (tabRect(currentIndex()).contains(e->pos()))
            cMgr.getCommandByName("Std_CloseActiveWindow")->addTo(menu);
        cMgr.getCommandByName("Std_CloseAllWindows")->addTo(menu);
        menu->addSeparator();
        cMgr.getCommandByName("Std_CascadeWindows")->addTo(menu);
        cMgr.getCommandByName("Std_TileWindows")->addTo(menu);
        menu->addSeparator();
        cMgr.getCommandByName("Std_Windows")->addTo(menu);
        menu->popup(e->globalPos());
    }

private:
    QMenu* menu;
};

#if defined(Q_OS_WIN32)
class MainWindowTabBar : public QTabBar
{
public:
    MainWindowTabBar(QWidget *parent) : QTabBar(parent)
    {
        setExpanding(false);
    }
protected:
    bool event(QEvent *e)
    {
        // show the tooltip if tab is too small to fit label
        if (e->type() != QEvent::ToolTip)
            return QTabBar::event(e);
        QSize size = this->size();
        QSize hint = sizeHint();
        if (shape() == QTabBar::RoundedWest || shape() == QTabBar::RoundedEast) {
            size.transpose();
            hint.transpose();
        }
        if (size.width() < hint.width())
            return QTabBar::event(e);
        e->accept();
        return true;
    }
    void tabInserted (int index)
    {
        // get all dock windows
        QList<QDockWidget*> dw = getMainWindow()->findChildren<QDockWidget*>();
        for (QList<QDockWidget*>::iterator it = dw.begin(); it != dw.end(); ++it) {
            // compare tab text and window title to get the right dock window
            if (this->tabText(index) == (*it)->windowTitle()) {
                QWidget* dock = (*it)->widget();
                if (dock) {
                    QIcon icon = dock->windowIcon();
                    if (!icon.isNull())
                        setTabIcon(index, icon);
                }
                break;
            }
        }
    }
};
#endif

} // namespace Gui

/* TRANSLATOR Gui::MainWindow */

MainWindow::MainWindow(QWidget * parent, Qt::WindowFlags f)
  : CustomTitleBarWindow(
        MainWindowParams::getCustomTitleBar()
            ? Mode::Custom
            : Mode::Native,
        parent)
{
    Q_UNUSED(f)  // CustomTitleBarWindow owns the window flags in Custom mode

    // Qt destroys and recreates a top-level's native window the first
    // time a render-to-texture child -- a QOpenGLWidget -- appears under
    // it: the surface it was created with cannot composite one, and
    // QOpenGLWidget's constructor asks its whole ancestry for it. The 3D
    // view is the first such child, which is why the *first* New
    // Document made the whole window vanish, taskbar entry and all, and
    // come back with the document in it, while every later one was
    // quiet.
    //
    // Ask for it here instead, where there is no native window yet, so
    // the window is created OpenGL-capable the first time and never has
    // to be recreated. The widget is kept for the window's lifetime
    // rather than constructed and thrown away: a destroyed one takes the
    // state back with it, and the first New Document vanished exactly as
    // before. It is hidden and 1x1, and an unshown QOpenGLWidget builds
    // no GL context.
    {
        auto warmSurface = new QOpenGLWidget(this);
        warmSurface->setObjectName(QStringLiteral("GLSurfaceWarmup"));
        warmSurface->resize(1, 1);
        warmSurface->hide();
    }

    // Every plain-text tooltip wrapped at show time (register 471): here,
    // where both ways a GUI starts -- the FreeCAD binary and
    // FreeCADGui.showMainWindow() -- pass, before any tip is shown.
    installToolTipWrapping();

    // The same trick, for Route D (docs/DeviceAdoption.md): a hidden
    // 1x1 QRhiWidget so that Qt builds this window's QRhi HERE, before
    // any 3D view exists. bgfx::init happens once per process, so
    // whichever device comes up first is the session's -- and if that
    // is a device bgfx made for itself, no later view can adopt Qt's.
    //
    // Beside the GL surface rather than instead of it: the two are not
    // alternatives. Adoption settles WHOSE device bgfx runs on; the GL
    // context is still what the frame is composited through until the
    // viewport itself becomes a QRhiWidget (stage 4).
    //
    // Opt-in (FC_RENDER_RHI=1), because creating this widget is not
    // free of consequence: it brings a QRhi up for the whole window,
    // and the code behind it links Qt private API.
    if (Render::QtRhi::available() && Render::QtRhi::warmupEnabled())
        Render::QtRhi::createWarmupSurface(this);

    d = new MainWindowP;
    d->splashscreen = nullptr;
    d->activeView = nullptr;
    d->whatsthis = false;
    d->assistant = new Assistant();

    // global access
    instance = this;

    d->connParam = App::GetApplication().GetUserParameter().signalParamChanged.connect(
        [this](ParameterGrp *Param, ParameterGrp::ParamType, const char *Name, const char *) {
            if (Param != d->hGrp || !Name)
                return;
            if (boost::equals(Name, "StatusBar")) {
                if(auto sb = getMainWindow()->statusBar())
                    sb->setVisible(d->hGrp->GetBool("StatusBar", sb->isVisible()));
            }
            else if (boost::equals(Name, "MainWindowState")) {
                OverlayManager::instance()->reload(OverlayManager::ReloadMode::ReloadPause);
                d->restoreStateTimer.start(100);
            }
            else if (boost::equals(Name, "CustomTitleBar")
                    || boost::equals(Name, "TitleBarToolBars")) {
                // Deferred, because the caller is usually a preference pack
                // part way through writing a hundred keys, and because
                // setCustomTitleBar() writes this one back and would arrive
                // here again mid-swap. Coalescing both keys into one pass is
                // what lets a theme name them independently.
                d->titleBarTimer.start(0);
            }
        },
        fastsignals::advanced_tag {});

    d->hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/MainWindow");
    d->hStatusBar = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/MainWindow/StatusBar");

    // After d->hGrp, which it reads, and before the menu bar exists, which is
    // what it decides the layout of.
    setupTitleBarMenu();

    d->saveStateTimer.setSingleShot(true);
    connect(&d->saveStateTimer, &QTimer::timeout, [this](){this->saveWindowSettings();});

    d->restoreStateTimer.setSingleShot(true);
    connect(&d->restoreStateTimer, &QTimer::timeout, [this](){
        d->restoreWindowState(QByteArray::fromBase64(d->hGrp->GetASCII("MainWindowState").c_str()));
        ToolBarManager::getInstance()->restoreState();
        OverlayManager::instance()->reload(OverlayManager::ReloadMode::ReloadResume);
    });

    d->titleBarTimer.setSingleShot(true);
    connect(&d->titleBarTimer, &QTimer::timeout, [this](){ applyTitleBarParams(); });

    // support for grouped dragging of dockwidgets
    // https://woboq.com/blog/qdockwidget-changes-in-56.html
    setDockOptions(dockOptions() | QMainWindow::GroupedDragging);

    // Create the layout containing the workspace and a tab bar
    d->mdiArea = new QMdiArea();
    new OpenEditMarks(this);
    // Movable tabs
    d->mdiArea->setTabsMovable(true);
    d->mdiArea->setTabPosition(QTabWidget::South);
    d->mdiArea->setViewMode(QMdiArea::TabbedView);
    auto tab = d->mdiArea->findChild<QTabBar*>();
    if (tab) {
        tab->setTabsClosable(true);
        // The tabs might be very wide
        tab->setExpanding(false);
        tab->setObjectName(QStringLiteral("mdiAreaTabBar"));
    }
    d->mdiArea->setVerticalScrollBarPolicy(Qt::ScrollBarAsNeeded);
    d->mdiArea->setHorizontalScrollBarPolicy(Qt::ScrollBarAsNeeded);
    d->mdiArea->setOption(QMdiArea::DontMaximizeSubWindowOnActivation, false);
    d->mdiArea->setActivationOrder(QMdiArea::ActivationHistoryOrder);
    d->mdiArea->setBackground(QBrush(QColor(160,160,160)));
    setCentralWidget(d->mdiArea);

    statusBar()->setObjectName(QStringLiteral("statusBar"));
    connect(statusBar(), &QStatusBar::messageChanged, this, &MainWindow::statusMessageChanged);

    // labels and progressbar
    d->status = new StatusBarObserver();
    d->actionLabel = new QLabel(statusBar());
    d->actionLabel->setObjectName(QStringLiteral("SB_ActionLabel"));
    d->actionLabel->setWindowTitle(tr("Message label"));
    // d->actionLabel->setMinimumWidth(120);

    d->sizeLabel = new DimensionWidget(statusBar());

    d->hintLabel = new InputHintWidget(statusBar());
    d->hintLabel->setObjectName(QStringLiteral("SB_HintLabel"));
    d->hintLabel->setWindowTitle(tr("Input hints"));
    // Hints must keep their full sizeHint and never be clipped.
    d->hintLabel->setSizePolicy(QSizePolicy::Minimum, QSizePolicy::Preferred);

    // Everything in the status bar goes through addStatusBarItem(), this
    // window's own widgets included. The order band is upstream's, so a
    // workbench widget registered at 550-699 lands where its author meant it
    // to: Preselection(0) on the left, then Progress(50), Input Hints(100),
    // [workbench 550-699], Notifications(800) and Unit System(1000) on the
    // right.
    addStatusBarItem(d->actionLabel,
                     {"actionLabel",
                      //: A context menu action showing or hiding the
                      //: preselection info in the status bar
                      tr("Preselection"),
                      StatusBarSlot::Left,
                      0,
                      true,
                      1});
    QProgressBar* progressBar = Gui::SequencerBar::instance()->getProgressBar(statusBar());
    progressBar->setWindowTitle(tr("Progress bar"));
    progressBar->setObjectName(QStringLiteral("SB_ProgressBar"));
    // The first of the right-hand, PERMANENT group, not the left slot that
    // upstream's band gives it. It lands in the same place -- behind the
    // preselection label, whose stretch takes the room before it -- but a
    // left item is hidden by QStatusBar whenever a temporary message is up,
    // and showStatus() puts one up for every warning and error. A recompute
    // that warned hid the label, and a progress bar shown then had nothing
    // before it: it sat at the left end, over the message.
    addStatusBarItem(progressBar,
                     {"progressBar", QString(), StatusBarSlot::Right, 50, true, 0});
    // Beside it, the stop button: shown while there is something to stop, and
    // taking its clicks while a sequence holds the input (Gui::BackgroundStop,
    // register 567). Not in the bar's context menu: it is shown by what runs
    addStatusBarItem(BackgroundStop::button(statusBar()),
                     {"stopButton", QString(), StatusBarSlot::Right, 51, false, 0});

    addStatusBarItem(d->hintLabel,
                     {"hintLabel",
                      //: A context menu action showing or hiding the input
                      //: hints in the status bar
                      tr("Input Hints"),
                      StatusBarSlot::Right,
                      100,
                      true,
                      0});
    addStatusBarItem(d->sizeLabel,
                     {"sizeLabel", QString(), StatusBarSlot::Right, 1000, true, 0});

    // The expression sandbox's two lights (docs/Sandbox.md 7.15), between
    // the notifications and the unit system, no title: not user-toggled.
    // The permission indicator (a popup-blocker analog) lights up while
    // expressions are blocked pending a grant; the sandbox indicator is
    // permanently lit, warning while expression Python runs in this
    // process, and a click flips it.
    addStatusBarItem(new Dialog::PermissionIndicator(statusBar()),
                     {"SB_PermissionIndicator", QString(), StatusBarSlot::Right, 900, false, 0});
    addStatusBarItem(new Dialog::SandboxIndicator(statusBar()),
                     {"SB_SandboxIndicator", QString(), StatusBarSlot::Right, 910, false, 0});
    // Beside it, the worker processes' master switch (Preferences/Workers:
    // Enabled, docs/WorkerProcess.md sec 106): lit while work may go to a
    // worker, a click flips it. Titled, so the status bar's menu can hide it
    addStatusBarItem(new WorkerIndicator(statusBar()),
                     {"SB_WorkerIndicator",
                      //: A context menu action showing or hiding the worker
                      //: processes' switch in the status bar
                      tr("Worker Processes"),
                      StatusBarSlot::Right,
                      915,
                      true,
                      0});

    auto notificationAreaEnabled = NotificationAreaParams::getNotificationAreaEnabled();

    NotificationArea* notificationArea = new NotificationArea(statusBar());
    notificationArea->setObjectName(QStringLiteral("notificationArea"));
    notificationArea->setStyleSheet(QStringLiteral("text-align:left;"));
    addStatusBarItem(notificationArea,
                     {"notificationArea",
                      //: A context menu action showing or hiding the
                      //: notification area in the status bar
                      tr("Notifications"),
                      StatusBarSlot::Right,
                      800,
                      false,
                      0});
    // This one has a preference of its own and is not the registry's to
    // remember, hence persistentVisibility=false above.
    notificationArea->setVisible(notificationAreaEnabled);

    // clears the action label
    d->actionTimer = new QTimer( this );
    d->actionTimer->setObjectName(QStringLiteral("actionTimer"));
    connect(d->actionTimer, &QTimer::timeout, this, [this]() {
        d->actionLabel->clear();
        announceActionMessage(QString());
    });

    // clear status type
    d->statusTimer = new QTimer( this );
    d->statusTimer->setObjectName(QStringLiteral("statusTimer"));
    connect(d->statusTimer, &QTimer::timeout, this, &MainWindow::clearStatus);

    // update gui timer
    d->activityTimer = new QTimer(this);
    d->activityTimer->setObjectName(QStringLiteral("activityTimer"));
    connect(d->activityTimer, &QTimer::timeout, this, &MainWindow::_updateActions);
    d->activityTimer->setSingleShot(false);
    d->activityTimer->start(150);

    // update view-sensitive commands when clipboard has changed
    QClipboard *clipbd = QApplication::clipboard();
    connect(clipbd, &QClipboard::dataChanged, this, [this]() {
        // Before the commands are asked: Std_Paste reads the list
        ClipboardFormats::invalidate();
        updateEditorActions();
    });

    d->windowMapper = new QSignalMapper(this);

    // connection between workspace, window menu and tab bar
#if QT_VERSION < QT_VERSION_CHECK(5,15,0)
    connect(d->windowMapper, qOverload<QWidget*>(&QSignalMapper::mapped),
            this, &MainWindow::onSetActiveSubWindow);
#elif QT_VERSION < QT_VERSION_CHECK(6,0,0)
    connect(d->windowMapper, &QSignalMapper::mappedWidget,
            this, &MainWindow::onSetActiveSubWindow);
#else
    connect(d->windowMapper, &QSignalMapper::mappedObject,
            this, [=](QObject* object) {
        onSetActiveSubWindow(qobject_cast<QWidget*>(object));
    });
#endif
    new StrayFocus(d->mdiArea);  // the area's child
    connect(d->mdiArea, &QMdiArea::subWindowActivated,
            this, &MainWindow::onWindowActivated);

    setupDockWindows();

    // accept drops on the window, get handled in dropEvent, dragEnterEvent
    setAcceptDrops(true);

    statusBar()->showMessage(tr("Ready"), 2001);
}

MainWindow::~MainWindow()
{
    delete d->status;
    delete d;
    instance = nullptr;
}

MainWindow* MainWindow::getInstance()
{
    // MainWindow has a public constructor
    return instance;
}

// Helper function to update dock widget according to the user parameter
// settings, e.g. register/unregister, enable/disable, show/hide.
template<class T>
static inline void _updateDockWidget(const char *name,
                                    bool enabled,
                                    bool show,
                                    Qt::DockWidgetArea pos,
                                    T callback)
{
    auto pDockMgr = DockWindowManager::instance();
    auto widget = pDockMgr->findRegisteredDockWindow(name);
    if (!enabled) {
        if(widget) {
            pDockMgr->removeDockWindow(widget);
            pDockMgr->unregisterDockWindow(name);
            widget->deleteLater();
        }
        return;
    }
    // Use callback to perform specific update for each type of dock widget
    widget = callback(widget);
    if(!widget)
        return;
    DockWindowManager::instance()->registerDockWindow(name, widget);
    if(show) {
        auto dock = pDockMgr->addDockWindow(
                widget->objectName().toUtf8().constData(), widget, pos);
        if(dock) {
            if(!dock->toggleViewAction()->isChecked())
                dock->toggleViewAction()->activate(QAction::Trigger);
            OverlayManager::instance()->refresh(dock);
        }
    }
}

// Reading "Enabled" twice with opposite defaults is how we tell an unset entry
// apart from one set to false. Only when it is unset -- a fresh profile, or one
// predating the separate tree/property docks -- do we fall back to the old
// per-dock visibility flag, which defaults to the split views.
static bool _treeViewEnabled()
{
    ParameterGrp::handle group = App::GetApplication().GetUserParameter().
            GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("DockWindows")->GetGroup("TreeView");
    bool enabled = group->GetBool("Enabled", true);
    if (enabled != group->GetBool("Enabled", false)) {
        enabled = App::GetApplication().GetUserParameter().GetGroup("BaseApp")
                        ->GetGroup("MainWindow")->GetGroup("DockWindows")->GetBool("Std_TreeView",true);
    }
    return enabled;
}

bool MainWindow::comboViewShowsModel()
{
    if (!_treeViewEnabled())
        return true;
    return App::GetApplication().GetUserParameter().GetGroup("BaseApp")
            ->GetGroup("Preferences")->GetGroup("DockWindows")
            ->GetGroup("ComboView")->GetBool("Enabled", false);
}

Qt::DockWidgetArea MainWindow::comboViewDockArea()
{
    // With the model in its own dock the combo view is nothing but the task
    // panel, and that belongs opposite the tree.
    return comboViewShowsModel() ? Qt::LeftDockWidgetArea : Qt::RightDockWidgetArea;
}

void MainWindow::initDockWindows(bool show)
{
    bool treeView = false;

    if (d->hiddenDockWindows.find("Std_TreeView") == std::string::npos) {
        //work through parameter.
        ParameterGrp::handle group = App::GetApplication().GetUserParameter().
                GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("DockWindows")->GetGroup("TreeView");
        bool enabled = _treeViewEnabled();
        group->SetBool("Enabled", enabled); //ensure entry exists.
        treeView = enabled;
        _updateDockWidget("Std_TreeView", enabled, show, Qt::LeftDockWidgetArea,
            [](QWidget *widget) {
                if(widget)
                    return widget;
                TreeDockWidget* tree = new TreeDockWidget(0,getMainWindow());
                tree->setObjectName(QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Tree view")));
                tree->setMinimumWidth(210);
                widget = tree;
                return widget;
            });
    }

    // Property view
    if (d->hiddenDockWindows.find("Std_PropertyView") == std::string::npos) {
        //work through parameter.
        ParameterGrp::handle group = App::GetApplication().GetUserParameter().
                GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("DockWindows")->GetGroup("PropertyView");
        bool enabled = treeView || group->GetBool("Enabled", false);
        if (!treeView && enabled != group->GetBool("Enabled", true)) {
            enabled = App::GetApplication().GetUserParameter().GetGroup("BaseApp")
                            ->GetGroup("MainWindow")->GetGroup("DockWindows")->GetBool("Std_PropertyView",false);
        }
        group->SetBool("Enabled", enabled); //ensure entry exists.
        _updateDockWidget("Std_PropertyView", enabled, show, Qt::LeftDockWidgetArea,
            [](QWidget *widget) {
                if(widget)
                    return widget;
                PropertyDockView* pcPropView = new PropertyDockView(0, getMainWindow());
                pcPropView->setObjectName(QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Property view")));
                pcPropView->setMinimumWidth(210);
                widget = pcPropView;
                return widget;
            });
    }

    // Combo view
    if (d->hiddenDockWindows.find("Std_ComboView") == std::string::npos) {
        bool enable = !treeView;
        if (!enable) {
            ParameterGrp::handle group = App::GetApplication().GetUserParameter().
                    GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("DockWindows")->GetGroup("ComboView");
            enable = group->GetBool("Enabled", false);
        }
        _updateDockWidget("Std_ComboView", true, show,
                enable ? Qt::LeftDockWidgetArea : Qt::RightDockWidgetArea,
            [enable](QWidget *widget) {
                auto pcComboView = qobject_cast<ComboView*>(widget);
                if(widget) {
                    if(pcComboView)
                        pcComboView->setShowModel(enable);
                    return widget;
                }
                pcComboView = new ComboView(enable, 0, getMainWindow());
                pcComboView->setObjectName(QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Combo View")));
                // its least width is its minimumSizeHint(): at least 150, and
                // what its task panel needs (registers 480, 501)
                widget = pcComboView;
                return widget;
            });
    }

    //Task List (task watcher).
    if (d->hiddenDockWindows.find("Std_TaskWatcher") == std::string::npos) {
        //work through parameter.
        ParameterGrp::handle group = App::GetApplication().GetUserParameter().
              GetGroup("BaseApp/Preferences/DockWindows/TaskWatcher");
        bool enabled = group->GetBool("Enabled", false);
        group->SetBool("Enabled", enabled); //ensure entry exists.
        _updateDockWidget("Std_TaskWatcher", enabled, show, Qt::RightDockWidgetArea,
            [](QWidget *widget) {
                if(widget)
                    return widget;
                widget = new TaskView::TaskView(getMainWindow());
                widget->setObjectName(QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Task List")));
                return widget;
            });
    }

    //Dag View.
    if (d->hiddenDockWindows.find("Std_DAGView") == std::string::npos) {
        //work through parameter.
        // old group name
        ParameterGrp::handle deprecateGroup = App::GetApplication().GetUserParameter().
              GetGroup("BaseApp")->GetGroup("Preferences");
        bool enabled = false;
        if (deprecateGroup->HasGroup("DAGView")) {
            deprecateGroup = deprecateGroup->GetGroup("DAGView");
            enabled = deprecateGroup->GetBool("Enabled", enabled);
        }
        // new group name
        ParameterGrp::handle group = App::GetApplication().GetUserParameter().
              GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("DockWindows")->GetGroup("DAGView");
        enabled = group->GetBool("Enabled", enabled);
        group->SetBool("Enabled", enabled); //ensure entry exists.

        _updateDockWidget("Std_DAGView", enabled, show, Qt::RightDockWidgetArea,
            [](QWidget *widget) {
                if(widget)
                    return widget;
                DAG::DockWindow *dagDockWindow = new DAG::DockWindow(nullptr, getMainWindow());
                dagDockWindow->setObjectName(QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","DAG View")));
                widget = dagDockWindow;
                return widget;
            });
    }
}

void MainWindow::setupDockWindows()
{
    // Report view must be created before PythonConsole!
    setupReportView();
    setupPythonConsole();
    setupSelectionView();
    setupTransactionLogView();
    setupAnimationTimeline();

    initDockWindows(false);
}

bool MainWindow::setupSelectionView()
{
    // Selection view
    if (d->hiddenDockWindows.find("Std_SelectionView") == std::string::npos) {
        auto pcSelectionView = new SelectionView(nullptr, this);
        pcSelectionView->setObjectName
            (QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Selection view")));
        pcSelectionView->setMinimumWidth(210);

        DockWindowManager* pDockMgr = DockWindowManager::instance();
        pDockMgr->registerDockWindow("Std_SelectionView", pcSelectionView);
        return true;
    }

    return false;
}

bool MainWindow::setupTransactionLogView()
{
    // The transaction log browser (docs/TransactionLogJournal.md sec 22.2)
    if (d->hiddenDockWindows.find("Std_TransactionLogView") == std::string::npos) {
        auto view = new DockWnd::TransactionLogView(nullptr, this);
        view->setObjectName
            (QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Transaction log")));

        DockWindowManager* pDockMgr = DockWindowManager::instance();
        pDockMgr->registerDockWindow("Std_TransactionLogView", view);
        return true;
    }

    return false;
}

bool MainWindow::setupAnimationTimeline()
{
    // The animation timeline (docs/Animation.md 3.9): a dock, so an overlay
    // like any other
    if (d->hiddenDockWindows.find("Std_AnimationTimeline") == std::string::npos) {
        auto view = new DockWnd::AnimationTimeline(this);
        view->setObjectName
            (QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Animation")));

        DockWindowManager* pDockMgr = DockWindowManager::instance();
        pDockMgr->registerDockWindow("Std_AnimationTimeline", view);
        return true;
    }

    return false;
}

bool MainWindow::setupReportView()
{
    // Report view
    if (d->hiddenDockWindows.find("Std_ReportView") == std::string::npos) {
        auto pcReport = new ReportOutput(this);
        pcReport->setWindowIcon(BitmapFactory().pixmap("MacroEditor"));
        pcReport->setObjectName
            (QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Report view")));

        DockWindowManager* pDockMgr = DockWindowManager::instance();
        pDockMgr->registerDockWindow("Std_ReportView", pcReport);

        auto rvObserver = new ReportOutputObserver(pcReport);
        qApp->installEventFilter(rvObserver);
        return true;
    }

    return false;
}

bool MainWindow::setupPythonConsole()
{
    // Python console
    if (d->hiddenDockWindows.find("Std_PythonView") == std::string::npos) {
        auto pcPython = new PythonConsole(this);
        pcPython->setWindowIcon(Gui::BitmapFactory().iconFromTheme("applications-python"));
        pcPython->setObjectName
            (QStringLiteral(QT_TRANSLATE_NOOP("QDockWidget","Python console")));

        DockWindowManager* pDockMgr = DockWindowManager::instance();
        pDockMgr->registerDockWindow("Std_PythonView", pcPython);
        return true;
    }

    return false;
}

namespace {

enum MenuType {
    ToolBarMenu,
    DockWindowMenu,
};

void populateMenu(QMenu *menu, MenuType type, bool popup,
                  const QString &shortcutPrefix = QString())
{
    auto mw = getMainWindow();
    // sorted by title, and a title may repeat: two panels titled the same each get an
    // entry, or the later replaces the earlier's and nothing reaches it any more (the
    // user, 2026-12-18: an empty "Transaction log" took the real one's entry)
    QMultiMap<QString, QAction*> actions;
    QString tooltip, ltooltip;
    QMenu *hiddenMenu = nullptr;
    QMenu *lockMenu = nullptr;
    menu->setToolTipsVisible(true);

    if (ViewParams::getEnableMenuBarCheckBox())
        popup = true;

    switch(type) {
    case ToolBarMenu: {
        tooltip = QObject::tr("Toggles this toolbar");
        ltooltip = QObject::tr("Lock this toolbar");
        lockMenu = new QMenu(QObject::tr("Lock toolbars"), menu);
        lockMenu->setToolTipsVisible(true);

        auto cb = [](bool checked) {ToolBarManager::getInstance()->setDefaultMovable(!checked);};
        QAction *lockAction = nullptr;
        if (popup) {
            QCheckBox *checkbox;
            lockAction = Action::addCheckBox(lockMenu, QObject::tr("Default"),
                    QObject::tr("Default locking of all toolbars"), QIcon(),
                    !ToolBarManager::getInstance()->isDefaultMovable(), &checkbox);
            QObject::connect(lockAction, &QAction::toggled, cb);
            QObject::connect(checkbox, &QCheckBox::toggled, cb);
        } else {
            lockAction = lockMenu->addAction(QObject::tr("Default"));
            QObject::connect(lockAction, &QAction::toggled, cb);
            lockAction->setToolTip(QObject::tr("Default locking of all toolbars"));
            lockAction->setCheckable(true);
            lockAction->setChecked(!ToolBarManager::getInstance()->isDefaultMovable());
        }

        // The toolbars parked in the menu bar and status bar, as a group. They
        // are the ones a stray drag pulls out of place most easily, and with a
        // custom title bar they share a row with the window drag area.
        auto titleCb = [](bool checked) {
            ToolBarManager::getInstance()->setTitleToolBarsLocked(checked);
        };
        const QString titleTitle = QObject::tr("Menu bar and status bar");
        const QString titleTip = QObject::tr("Lock the toolbars docked in the menu bar and the status bar");
        const bool titleLocked = ToolBarManager::getInstance()->areTitleToolBarsLocked();
        if (popup) {
            QCheckBox *checkbox;
            auto wa = Action::addCheckBox(lockMenu, titleTitle, titleTip, QIcon(),
                    titleLocked, &checkbox);
            QObject::connect(wa, &QWidgetAction::toggled, titleCb);
            QObject::connect(checkbox, &QCheckBox::toggled, titleCb);
        } else {
            auto act = lockMenu->addAction(titleTitle);
            act->setToolTip(titleTip);
            act->setCheckable(true);
            act->setChecked(titleLocked);
            QObject::connect(act, &QAction::toggled, titleCb);
        }

        lockMenu->addSeparator();

        bool relocate = false;
        QRect rectMain(mw->mapToGlobal(QPoint(0,0)), QSize(mw->width()-20, mw->height()-20));

        for (auto toolbar : mw->findChildren<QToolBar*>()) {
            auto action = toolbar->toggleViewAction();
            auto parent = toolbar->parentWidget();

            relocate = relocate || (toolbar->isFloating()
                    && !rectMain.contains(toolbar->mapToGlobal(QPoint(0,0))));

            // A toolbar parked in one of the three toolbar areas belongs here
            // too, and asking the manager which area owns it is the only test
            // that survives a custom title bar -- the two menu-bar areas then
            // sit in the title bar, not in the menu bar.
            if (parent == mw
                    || parent == mw->statusBar()
                    || ToolBarManager::getInstance()->getToolBarArea(toolbar)
                    || (parent && parent->parentWidget() == mw->statusBar())) {
                // Some misbehaved code may force the toolbar to be visible
                // while hiding its action, which causes the user to be unable
                // to switch it off. We'll just include those actions anyway.
                if ((action->isVisible() || toolbar->isVisible()) && action->text().size()) {
                    action->setVisible(true);
                    actions.insert(action->text(), action);
                    auto cb = [toolbar](bool checked) {toolbar->setMovable(!checked);};
                    if (!popup) {
                        auto act = lockMenu->addAction(action->text());
                        act->setToolTip(ltooltip);
                        act->setIcon(action->icon());
                        act->setCheckable(true);
                        act->setChecked(!toolbar->isMovable());
                        QObject::connect(act, &QAction::toggled, cb);
                        continue;
                    }
                    QCheckBox *checkbox;
                    auto wa = Action::addCheckBox(lockMenu, action->text(),
                            ltooltip, action->icon(), !toolbar->isMovable(), &checkbox);
                    QObject::connect(wa, &QWidgetAction::toggled, cb);
                    QObject::connect(lockAction, &QAction::toggled, [checkbox](bool checked){
                        QSignalBlocker block(checkbox);
                        checkbox->setChecked(checked);
                    });
                }
#ifdef FC_DEBUG
                else {
                    actions.insert(action->text().size() ? action->text() : toolbar->objectName(), action);
                    if (!hiddenMenu) {
                        hiddenMenu = new QMenu(QObject::tr("Other toolbars"), menu);
                        hiddenMenu->setToolTipsVisible(true);
                    }
                }
#endif
            }
        }

        if (relocate) {
            // At least for MacOS, it is possible to move the toolbar outside
            // the screen making it impossible to move back
            menu->addAction(QObject::tr("Relocate outlier toolbars"), [rectMain]() {
                for (auto tb : getMainWindow()->findChildren<QToolBar*>()) {
                    if (!tb->isFloating())
                        continue;
                    QPoint pos = tb->mapToGlobal(QPoint(0,0));
                    if (rectMain.contains(pos))
                        continue;
                    tb->move(QPoint(std::min(std::max(pos.x(), rectMain.left()), rectMain.right()),
                                    std::min(std::max(pos.y(), rectMain.top()), rectMain.bottom())));
                }
            });
            menu->addSeparator();
        }
        break;
    }
    case DockWindowMenu:
        tooltip = QObject::tr("Toggles this dockable window");
        for(auto dock : mw->findChildren<QDockWidget*>()) {
            auto action = dock->toggleViewAction();
            actions.insert(action->text(), action);
            if (!hiddenMenu && !action->isVisible()) {
                hiddenMenu = new QMenu(QObject::tr("Other dockables"), menu);
                hiddenMenu->setToolTipsVisible(true);
            }
        }
    }

    auto addCheckBox = [&](QMenu *m, const QString &title, QAction *action) {
        QCheckBox *checkbox;
        auto wa = Action::addCheckBox(
                m, title, tooltip, action->icon(), action->isChecked(), &checkbox);
        QObject::connect(checkbox, SIGNAL(toggled(bool)), action, SIGNAL(triggered(bool)));
        QObject::connect(wa, SIGNAL(triggered(bool)), action, SIGNAL(triggered(bool)));
        return wa;
    };

    if (!popup || shortcutPrefix.isEmpty()) {
        for(auto it=actions.begin(); it!=actions.end(); ++it) {
            auto action = *it;
            auto m = hiddenMenu && !action->isVisible() ? hiddenMenu : menu;
            if (!popup)
                m->addAction(action);
            else
                addCheckBox(m, it.key(), action);
        }
    }
    else {
        // Auto assign shortcuts. Try to reuse old one so that the shortcut won't
        // jump around due to the fact that the actions are sorted by their names.
        std::map<int, std::pair<QString, QAction*>> shortcutMap;
        for(auto it=actions.begin(); it!=actions.end();) {
            auto action = *it;
            if (hiddenMenu && !action->isVisible()) {
                addCheckBox(hiddenMenu, it.key(), action);
                it = actions.erase(it);
                continue;
            }
            QString shortcut = action->shortcut().toString();
            if (shortcut.startsWith(shortcutPrefix)) {
                int idx = shortcut.right(shortcut.size()-shortcutPrefix.size()).toInt();
                if (!shortcutMap.emplace(idx, std::make_pair(it.key(), action)).second) {
                    action->setShortcut(QString());
                } else {
                    it = actions.erase(it);
                    continue;
                }
            }
            ++it;
        }
        int i = 1;
        for(auto it=actions.begin(); it!=actions.end(); ++it) {
            for (; shortcutMap.count(i); ++i);
            shortcutMap.emplace(i,std::make_pair(it.key(), it.value()));
        }

        for (const auto &v : shortcutMap) {
            int idx = v.first;
            QString title = v.second.first;
            QAction *action = v.second.second;
            QString shortcut;
            if (idx <= 9) {
                shortcut = QStringLiteral("%1%2").arg(shortcutPrefix).arg(idx);
                title += QStringLiteral("  (%1)").arg(shortcut);
            }
            auto wa = addCheckBox(menu, title, action);
            wa->setShortcut(shortcut);
            action->setShortcut(shortcut);
        }
    }

    if (hiddenMenu)
        menu->addMenu(hiddenMenu);
    if (lockMenu)
        menu->addMenu(lockMenu);
}

} // anonymous namespace

QMenu* MainWindow::createPopupMenu ()
{
    QMenu *menu = new QMenu(this);
    populateMenu(menu, DockWindowMenu, true);
    menu->addSeparator();
    populateMenu(menu, ToolBarMenu, true);
    menu->addSeparator();

    Workbench* wb = WorkbenchManager::instance()->active();
    if (wb) {
        MenuItem item;
        wb->createMainWindowPopupMenu(&item);
        if (item.hasItems()) {
            menu->addSeparator();
            QList<MenuItem*> items = item.getItems();
            for (const auto & item : items) {
                if (item->command() == "Separator") {
                    menu->addSeparator();
                }
                else {
                    Command* cmd = Application::Instance->commandManager().getCommandByName(item->command().c_str());
                    if (cmd) cmd->addTo(menu);
                }
            }
        }
    }

    return menu;
}

void MainWindow::tile()
{
    d->mdiArea->tileSubWindows();
}

void MainWindow::cascade()
{
    d->mdiArea->cascadeSubWindows();
}

void MainWindow::closeActiveWindow ()
{
    d->mdiArea->closeActiveSubWindow();
}

int MainWindow::confirmSave(const char *docName, QWidget *parent, bool addCheckbox) {
    QMessageBox box(parent?parent:this);
    box.setIcon(QMessageBox::Question);
    box.setWindowTitle(QObject::tr("Unsaved document"));
    if(docName)
        box.setText(QObject::tr("Do you want to save your changes to document '%1' before closing?")
                    .arg(QString::fromUtf8(docName)));
    else
        box.setText(QObject::tr("Do you want to save your changes to document before closing?"));

    box.setInformativeText(QObject::tr("If you don't save, your changes will be lost."));
    box.setStandardButtons(QMessageBox::Discard | QMessageBox::Cancel | QMessageBox::Save);
    box.setDefaultButton(QMessageBox::Save);
    box.setEscapeButton(QMessageBox::Cancel);

    QCheckBox checkBox(QObject::tr("Apply answer to all"));
    ParameterGrp::handle hGrp;
    if(addCheckbox) {
         hGrp = App::GetApplication().GetUserParameter().
            GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("General");
        checkBox.setChecked(hGrp->GetBool("ConfirmAll",false));
        checkBox.blockSignals(true);
        box.addButton(&checkBox, QMessageBox::ResetRole);
    }

    // add shortcuts
    QAbstractButton* saveBtn = box.button(QMessageBox::Save);
    if (saveBtn->shortcut().isEmpty()) {
        QString text = saveBtn->text();
        text.prepend(QLatin1Char('&'));
        saveBtn->setShortcut(QKeySequence::mnemonic(text));
    }

    QAbstractButton* discardBtn = box.button(QMessageBox::Discard);
    if (discardBtn->shortcut().isEmpty()) {
        QString text = discardBtn->text();
        text.prepend(QLatin1Char('&'));
        discardBtn->setShortcut(QKeySequence::mnemonic(text));
    }

    int res = ConfirmSaveResult::Cancel;
    box.adjustSize(); // Silence warnings from Qt on Windows
    switch (box.exec())
    {
    case QMessageBox::Save:
        res = checkBox.isChecked()?ConfirmSaveResult::SaveAll:ConfirmSaveResult::Save;
        break;
    case QMessageBox::Discard:
        res = checkBox.isChecked()?ConfirmSaveResult::DiscardAll:ConfirmSaveResult::Discard;
        break;
    }
    if(addCheckbox && res)
        hGrp->SetBool("ConfirmAll",checkBox.isChecked());
    return res;
}

bool MainWindow::isClosingAll() const
{
    return d->_closingAll;
}

bool MainWindow::closeAllDocuments (bool close)
{
    Base::StateLocker guard(d->_closingAll);
    auto docs = App::GetApplication().getDocuments();
    try {
        docs = App::Document::getDependentDocuments(docs, true);
    }
    catch(Base::Exception &e) {
        e.ReportException();
    }

    bool checkModify = true;
    bool saveAll = false;
    int failedSaves = 0;
    QStringList inPart;

    for (auto doc : docs) {
        auto gdoc = Application::Instance->getDocument(doc);
        if (!gdoc)
            continue;
        if (!gdoc->canClose(false))
            return false;
        // Changed, and no save can keep it (register 1395)
        if (doc->testStatus(App::Document::PartialDoc) && doc->isChanged())
            inPart << QString::fromUtf8(doc->Label.getValue());
        if (!gdoc->hasChangesToSave())
            continue;
        // A branch served to others has no window. With nobody before this one
        // either, a question would hold up the leaving for good
        if (doc->testStatus(App::Document::VersionDoc) && gdoc->getMDIViews().empty()
                && (!isVisible()
                    || QGuiApplication::platformName() == QLatin1String("offscreen"))) {
            Base::Console().Warning("'%s' is closed with changes that were not saved\n",
                                    gdoc->nameInQuestions().toUtf8().constData());
            continue;
        }
        bool save = saveAll;
        if (!save && checkModify) {
            int res = confirmSave(gdoc->nameInQuestions().toUtf8().constData(), this,
                                  docs.size()>1);
            switch (res)
            {
            case ConfirmSaveResult::Cancel:
                return false;
            case ConfirmSaveResult::SaveAll:
                saveAll = true;
                /* FALLTHRU */
            case ConfirmSaveResult::Save:
                save = true;
                break;
            case ConfirmSaveResult::DiscardAll:
                checkModify = false;
            }
        }

        if (save) {
            App::SaveTrigger trigger("close-all-confirm");
            if (!gdoc->saveToClose())
                failedSaves++;
        }
    }

    if (checkModify && !inPart.isEmpty() && !Gui::Document::confirmLostInPart(inPart))
        return false;

    if (failedSaves > 0) {
        int ret = QMessageBox::question(
            getMainWindow(),
            QObject::tr("%1 Document(s) not saved").arg(QString::number(failedSaves)),
            QObject::tr("Some documents could not be saved. Do you want to cancel closing?"),
            QMessageBox::Discard | QMessageBox::Cancel,
            QMessageBox::Cancel);
        if (ret == QMessageBox::Cancel)
            return false;
    }

    if (close)
        App::GetApplication().closeAllDocuments();

    return true;
}

void MainWindow::activateNextWindow ()
{
    auto tab = d->mdiArea->findChild<QTabBar*>();
    if (tab && tab->count() > 0) {
        int index = (tab->currentIndex() + 1) % tab->count();
        tab->setCurrentIndex(index);
    }
}

void MainWindow::activatePreviousWindow ()
{
    auto tab = d->mdiArea->findChild<QTabBar*>();
    if (tab && tab->count() > 0) {
        int index = (tab->currentIndex() + tab->count() - 1) % tab->count();
        tab->setCurrentIndex(index);
    }
}

void MainWindow::activateWorkbench(const QString& name)
{
    ParameterGrp::handle hGrp = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    bool saveWB = hGrp->GetBool("SaveWBbyTab", Gui::ViewParams::defaultSaveWBbyTab());
    QMdiSubWindow* subWin = d->mdiArea->activeSubWindow();
    if (subWin && saveWB) {
        // A view of its own workbench keeps its own, beside the tab's (ViewWorkbench)
        MDIView* view = activeWindow();
        QObject* place = view && !view->ownWorkbench().isEmpty() ? static_cast<QObject*>(view)
                                                                 : subWin;
        if (place->property("ownWB").toString() != name) {
            place->setProperty("ownWB", name);
        }
    }
    // emit this signal
    Q_EMIT workbenchActivated(name);
    updateActions(true);
}

void MainWindow::whatsThis()
{
    QWhatsThis::enterWhatsThisMode();
}

void MainWindow::showDocumentation(const QString& help)
{
    Base::PyGILStateLocker lock;
    PyObject* module = PyImport_ImportModule("Help");
    if (module) {
        Py_DECREF(module);
        Gui::Command::addModule(Gui::Command::Gui,"Help");
        Gui::Command::doCommand(Gui::Command::Gui,"Help.show(\"%s\")", help.toStdString().c_str());
    }
    else {
        PyErr_Clear();
        QUrl url(help);
        if (url.scheme().isEmpty()) {
            QMessageBox msgBox(getMainWindow());
            msgBox.setWindowTitle(tr("Help addon needed!"));
            msgBox.setText(tr("The Help system of %1 is now handled by the \"Help\" addon. "
               "It can easily be installed via the Addons Manager").arg(QString(qApp->applicationName())));
            QAbstractButton* pButtonAddonMgr = msgBox.addButton(tr("Open Addon Manager"), QMessageBox::YesRole);
            msgBox.addButton(QMessageBox::Ok);
            msgBox.exec();
            if (msgBox.clickedButton() == pButtonAddonMgr) {
                ParameterGrp::handle hGrp = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/Addons");
                hGrp->SetASCII("SelectedAddon", "Help");
                Gui::Command::doCommand(Gui::Command::Gui,"Gui.runCommand('Std_AddonMgr',0)");
            }
        }
        else {
            QDesktopServices::openUrl(url);
        }
    }
}

bool MainWindow::event(QEvent *e)
{
    if (e->type() == QEvent::WindowStateChange) {
        if (isMaximized()
                && d->_showNormal.isValid()
                && d->_showNormal > QTime::currentTime())
        {
            QMetaObject::invokeMethod(this, "showNormal", Qt::QueuedConnection);
        }
        d->_showNormal = QTime();
    }
    if (e->type() == QEvent::EnterWhatsThisMode) {
        // Unfortunately, for top-level widgets such as menus or dialogs we
        // won't be notified when the user clicks the link in the hypertext of
        // the what's this text. Thus, we have to install the main window to
        // the application to observe what happens in eventFilter().
        d->whatstext.clear();
        if (!d->whatsthis) {
            d-> whatsthis = true;
            qApp->installEventFilter(this);
        }
    }
    else if (e->type() == QEvent::LeaveWhatsThisMode) {
        // Here we can't do anything because this event is sent
        // before the WhatThisClicked event is sent. Thus, we handle
        // this in eventFilter().
    }
    else if (e->type() == QEvent::WhatsThisClicked) {
        auto wt = static_cast<QWhatsThisClickedEvent*>(e);
        showDocumentation(wt->href());
    }
    else if (e->type() == QEvent::ApplicationWindowIconChange) {
        // if application icon changes apply it to the main window and the "About..." dialog
        this->setWindowIcon(QApplication::windowIcon());
        Command* about = Application::Instance->commandManager().getCommandByName("Std_About");
        if (about) {
            Action* action = about->getAction();
            if (action) action->setIcon(QApplication::windowIcon());
        }
    }
    else if (e->type() == Spaceball::ButtonEvent::ButtonEventType) {
        auto buttonEvent = dynamic_cast<Spaceball::ButtonEvent *>(e);
        if (!buttonEvent)
            return true;
        buttonEvent->setHandled(true);
        //only going to respond to button press events.
        if (buttonEvent->buttonStatus() != Spaceball::BUTTON_PRESSED)
            return true;
        ParameterGrp::handle group = App::GetApplication().GetUserParameter().GetGroup("BaseApp")->
                GetGroup("Spaceball")->GetGroup("Buttons");
        QByteArray groupName(QVariant(buttonEvent->buttonNumber()).toByteArray());
        if (group->HasGroup(groupName.data())) {
            ParameterGrp::handle commandGroup = group->GetGroup(groupName.data());
            std::string commandName(commandGroup->GetASCII("Command"));
            if (commandName.empty())
                return true;
            else
                Application::Instance->commandManager().runCommandByName(commandName.c_str());
        }
        else
            return true;
    }
    else if (e->type() == Spaceball::MotionEvent::MotionEventType) {
        auto motionEvent = dynamic_cast<Spaceball::MotionEvent *>(e);
        if (!motionEvent)
            return true;
        motionEvent->setHandled(true);
        Gui::Document *doc = Application::Instance->activeDocument();
        if (!doc)
            return true;
        auto temp = dynamic_cast<View3DInventor *>(doc->getActiveView());
        if (!temp)
            return true;
        View3DInventorViewer *view = temp->getViewer();
        if (view) {
            Spaceball::MotionEvent anotherEvent(*motionEvent);
            qApp->sendEvent(view, &anotherEvent);
        }
        return true;
    }else if(e->type() == QEvent::StatusTip) {
        // make sure warning and error message don't get blocked by tooltips
        if(std::abs(d->currentStatusType) <= MainWindow::Wrn)
            return true;
    }
    return CustomTitleBarWindow::event(e);
}

bool MainWindow::eventFilter(QObject* o, QEvent* e)
{
    if (o != this) {
        if (e->type() == QEvent::WindowStateChange) {
            // notify all mdi views when the active view receives a show normal, show minimized
            // or show maximized event
            auto view = qobject_cast<MDIView*>(o);
            if (view) { // emit this signal
                Qt::WindowStates oldstate = static_cast<QWindowStateChangeEvent*>(e)->oldState();
                Qt::WindowStates newstate = view->windowState();
                if (oldstate != newstate)
                    Q_EMIT windowStateChanged(view);
            }
        }

        // We don't want to show the bubble help for the what's this text but want to
        // start the help viewer with the according key word.
        // Thus, we have to observe WhatThis events if called for a widget, use its text and
        // must avoid to make the bubble widget visible.
        if (e->type() == QEvent::WhatsThis) {
            if (!o->isWidgetType())
                return false;
            // clicked on a widget in what's this mode
            auto w = static_cast<QWidget *>(o);
            d->whatstext = w->whatsThis();
        }
        if (e->type() == QEvent::WhatsThisClicked) {
            // if the widget is a top-level window
            if (o->isWidgetType() && qobject_cast<QWidget*>(o)->isWindow()) {
                // re-direct to the widget
                QApplication::sendEvent(this, e);
            }
        }
        // special treatment for menus because they directly call QWhatsThis::showText()
        // whereby we must be informed for which action the help should be shown
        if (o->inherits("QMenu") && QWhatsThis::inWhatsThisMode()) {
            bool whatthis = false;
            if (e->type() == QEvent::KeyPress) {
                auto ke = static_cast<QKeyEvent*>(e);
                if (ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter || ke->key() == Qt::Key_F1)
                    whatthis = true;
            }
            else if (e->type() == QEvent::MouseButtonRelease)
                whatthis = true;
            else if (e->type() == QEvent::EnterWhatsThisMode)
                whatthis = true;
            if (whatthis) {
                QAction* cur = static_cast<QMenu*>(o)->activeAction();
                if (cur) {
                    // get the help text for later usage
                    QString s = cur->whatsThis();
                    if (s.isEmpty())
                        s = static_cast<QMenu*>(o)->whatsThis();
                    d->whatstext = s;
                }
            }
        }
        if (o->inherits("QWhatsThat") && e->type() == QEvent::Show) {
            // the bubble help should become visible which we avoid by marking the widget
            // that it is out of range. Instead of, we show the help viewer
            if (!d->whatstext.isEmpty()) {
                QWhatsThisClickedEvent e(d->whatstext);
                QApplication::sendEvent(this, &e);
            }
            static_cast<QWidget *>(o)->setAttribute(Qt::WA_OutsideWSRange);
            o->deleteLater();
            return true;
        }
        if (o->inherits("QWhatsThat") && e->type() == QEvent::Hide) {
            // leave what's this mode
            if (d->whatsthis) {
                d->whatsthis = false;
                d->whatstext.clear();
                qApp->removeEventFilter(this);
            }
        }
    }

    return CustomTitleBarWindow::eventFilter(o, e);
}

void MainWindow::addWindow(MDIView* view)
{
    // make workspace parent of view
    bool isempty = d->mdiArea->subWindowList().isEmpty();
    auto child = qobject_cast<QMdiSubWindow*>(view->parentWidget());
    if(!child) {
        child = new QMdiSubWindow(d->mdiArea->viewport());
        child->setAttribute(Qt::WA_DeleteOnClose);
        child->setWidget(view);
        child->setWindowIcon(view->windowIcon());
        QMenu* menu = child->systemMenu();

        // See StdCmdCloseActiveWindow (#0002631)
        QList<QAction*> acts = menu->actions();
        for (auto & act : acts) {
            if (act->shortcut() == QKeySequence(QKeySequence::Close)) {
                act->setShortcuts(QList<QKeySequence>());
                break;
            }
        }

        QAction* action = menu->addAction(tr("Close All"));
        connect(action, &QAction::triggered, d->mdiArea, &QMdiArea::closeAllSubWindows);
        d->mdiArea->addSubWindow(child);
    }

    connect(view, &MDIView::message, this, &MainWindow::showMessage);
    connect(this, &MainWindow::windowStateChanged, view, &MDIView::windowStateChanged);

    // listen to the incoming events of the view
    view->installEventFilter(this);

    // show the very first window in maximized mode
    if (isempty)
        view->showMaximized();
    else
        view->show();
}

/**
 * Removes the instance of Gui::MDiView from the main window and sends am event
 * to the parent widget, a QMdiSubWindow to delete itself.
 * If you want to avoid that the Gui::MDIView instance gets destructed too you
 * must reparent it afterwards, e.g. set parent to NULL.
 */
void MainWindow::removeWindow(Gui::MDIView* view, bool close)
{
    // free all connections
    disconnect(view, &MDIView::message, this, &MainWindow::showMessage);
    disconnect(this, &MainWindow::windowStateChanged, view, &MDIView::windowStateChanged);

    view->removeEventFilter(this);

    // check if the focus widget is a child of the view
    QWidget* foc = this->focusWidget();
    if (foc) {
        QWidget* par = foc->parentWidget();
        while (par) {
            if (par == view) {
                foc->clearFocus();
                break;
            }
            par = par->parentWidget();
        }
    }

    // A view embedded in a split view cell (Gui::ViewArea) has the cell
    // for a parent, and deleting that -- which is what the rest of this
    // function would do -- takes a tile out of the area behind its back:
    // no collapse of the splitter left with one child, no other cell made
    // active. The area knows how a view leaves it.
    if (close) {
        auto area = ViewArea::areaOf(view);
        if (area && area->removeView(view)) {
            updateActions();
            return;
        }
    }

    QWidget* parent = view->parentWidget();

    // The call of 'd->mdiArea->removeSubWindow(parent)' causes the QMdiSubWindow
    // to lose its parent and thus the notification in QMdiSubWindow::closeEvent
    // of other mdi windows to get maximized if this window is maximized will fail.
    // However, we must let it here otherwise deleting MDI child views directly can
    // cause other problems.
    //
    // The above mentioned problem can be fixed by setParent(0) which triggers a
    // ChildRemoved event being handled properly inside QMidArea::viewportEvent()
    //
    auto subwindow = qobject_cast<QMdiSubWindow*>(parent);
    if(subwindow && d->mdiArea->subWindowList().contains(subwindow)) {
        // Out of the area a maximized sub window shows itself again as a
        // top-level window of the area's size, on top of the main window
        // until its deferred delete runs -- which a nested event loop puts
        // off indefinitely. On macOS that window occludes the main one, so
        // Qt stops painting every 3D view in it. The show happens inside
        // setParent (hiding first does not stop it), and for that moment
        // the sub window was a real top-level window that took the focus
        // from whatever had it; it is going (close: deleted below), so it
        // never reaches the screen.
        if (close)
            subwindow->setAttribute(Qt::WA_DontShowOnScreen);
        subwindow->setParent(nullptr);
        subwindow->hide();

        assert(!d->mdiArea->subWindowList().contains(subwindow));
        // d->mdiArea->removeSubWindow(parent);
    }
    else if(close && parent && !subwindow) {
        // A view in a tab left the screen with its sub window above. One
        // in a ViewArea cell would stay shown until the deferred delete
        // below, and whatever is closed before the event loop turns hands
        // it the keyboard: a spreadsheet's view, removed because its sheet
        // is being deleted, then reads that sheet -- the sheet deleted and
        // its document closed in one go was a segmentation fault
        // (tests/gui/sheet-view-reopen.py). Off the screen at once, as in
        // a tab.
        view->hide();
    }

    // A view replaced out of a ViewArea cell arrives here half-closed:
    // released from the cell (no parent) with its deferred delete still
    // pending. There is nothing to close on its behalf.
    if(close && parent)
        parent->deleteLater();
    updateActions();
}

void MainWindow::tabChanged(MDIView* view)
{
    Q_UNUSED(view);
    updateActions();
}

void MainWindow::tabCloseRequested(int index)
{
    auto tab = d->mdiArea->findChild<QTabBar*>();
    if (index < 0 || index >= tab->count())
        return;

    const QList<QMdiSubWindow *> subWindows = d->mdiArea->subWindowList();
    Q_ASSERT(index < subWindows.size());

    QMdiSubWindow *subWindow = d->mdiArea->subWindowList().at(index);
    Q_ASSERT(subWindow);
    subWindow->close();
    updateActions();
}

void MainWindow::onSetActiveSubWindow(QWidget *window)
{
    if (!window)
        return;
    d->mdiArea->setActiveSubWindow(qobject_cast<QMdiSubWindow *>(window));
    updateActions();
}

void MainWindow::setActiveWindow(MDIView* view)
{
    // A container view (Gui::ViewArea) resolves to its focused embedded
    // child, so the active view is always one commands can work on.
    if (view)
        view = view->activeSubView();
    if (!view || d->activeView == view)
        return;
    // The container follows: the view's cell becomes its active one, and
    // takes the keyboard from another cell. Left where they were, the
    // container went on answering with the other cell's view whenever it
    // was the one asked -- "maximize view cell", this window activated
    // again, its tab come back to -- drew its border round that cell, and
    // a click into it moved no focus and so did nothing
    // (docs/SplitViews.md sec 21).
    if (ViewArea *area = ViewArea::areaOf(view)) {
        area->noteActiveView(view);
        // The keyboard went into the cell with that when it was in
        // another, and the container then made the view the active one
        // itself (ViewArea::onFocusChanged)
        if (d->activeView == view)
            return;
    }
    // An embedded view's QMdiSubWindow is not its direct parent; walk up.
    QWidget* sub = view->parentWidget();
    while (sub && !qobject_cast<QMdiSubWindow*>(sub))
        sub = sub->parentWidget();
    onSetActiveSubWindow(sub);
    d->activeView = view;
    Application::Instance->viewActivated(view);
    updateActions();
}

void MainWindow::dropActiveWindow(MDIView* view, Document* own, Document* leaving)
{
    // The active window is a QPointer and lets go of a view only when the
    // view is deleted -- a deferred delete, 110-180 ms after its close on
    // the box where it was measured. A closed view whose document has
    // another view is detached at its close (MDIView::closeEvent), and in
    // between the menus' update asked it for Undo and Redo with no
    // document (docs/HandsOnQueue.md entry 132: a page view's onHasMsg,
    // during page exports to PDF). Nothing moves the active window then
    // unless Qt activates another sub window, which it need not.
    if (!view || d->activeView != view)
        return;
    // Who takes over. A cell of a split view whose sub window stays open:
    // Qt activates nothing there, the sub window being the active one
    // still, and the split view hands over to a cell beside it only when
    // the closed view is deleted (ViewArea::childViewGone) -- on a screen
    // the keyboard moving into that cell does it sooner, offscreen nothing
    // does. So a cell beside it now, one of the same document first. Not
    // \a view, a view that has left its document, or one of \a leaving,
    // a document going with it.
    MDIView* next = nullptr;
    if (ViewArea* area = ViewArea::areaOf(view)) {
        std::vector<MDIView*> cells;
        for (auto cell : area->cells()) {
            if (cell->childView())
                cells.push_back(cell->childView()->activeSubView());
        }
        auto eligible = [&](MDIView* candidate) {
            return candidate && candidate != view && candidate->getGuiDocument()
                && candidate->getGuiDocument() != leaving;
        };
        for (auto candidate : cells) {
            if (eligible(candidate) && (!own || candidate->getGuiDocument() == own)) {
                next = candidate;
                break;
            }
        }
        for (auto it = cells.begin(); !next && it != cells.end(); ++it) {
            if (eligible(*it))
                next = *it;
        }
    }
    if (next) {
        // The usual path: the cell made its split view's active one, and
        // the view activated through its sub window -- one activation,
        // heard by the commands, the tree and whatever else follows it
        setActiveWindow(next);
        if (d->activeView != next) {
            d->activeView = next;
            Application::Instance->viewActivated(next);
        }
    }
    else {
        // A whole sub window going: Qt activates the next one itself, as
        // it chooses, and onWindowActivated takes it then. Until it does,
        // no active view rather than this one. Qt need not -- offscreen,
        // the main window not active, a closed page view's sub window
        // stays the active one until it is gone -- and then the window is
        // picked here once the close has run its course: a view of the
        // same document first, then the latest activated.
        d->activeView = nullptr;
        ViewWorkbench::later();
        QPointer<MDIView> closing(view);
        // By name: a document can be gone by then
        auto nameOf = [](const Document* doc) {
            return doc ? std::string(doc->getDocument()->getName()) : std::string();
        };
        QTimer::singleShot(0, this, [this, closing, ownName = nameOf(own),
                                     leavingName = nameOf(leaving), nameOf]() {
            if (d->activeView)
                return;
            std::vector<MDIView*> order;
            const auto subs = d->mdiArea->subWindowList(QMdiArea::ActivationHistoryOrder);
            for (auto it = subs.crbegin(); it != subs.crend(); ++it) {
                if (auto top = dynamic_cast<MDIView*>((*it)->widget()))
                    order.push_back(top->activeSubView());
            }
            auto eligible = [&](MDIView* candidate) {
                return candidate && candidate != closing.data()
                    && (candidate->isPassive() || candidate->getGuiDocument())
                    && (leavingName.empty() || nameOf(candidate->getGuiDocument()) != leavingName);
            };
            MDIView* next = nullptr;
            for (auto candidate : order) {
                if (!ownName.empty() && eligible(candidate)
                        && nameOf(candidate->getGuiDocument()) == ownName) {
                    next = candidate;
                    break;
                }
            }
            for (auto it = order.begin(); !next && it != order.end(); ++it) {
                if (eligible(*it))
                    next = *it;
            }
            if (next)
                setActiveWindow(next);
        });
    }
    updateActions();
}

void MainWindow::onWindowActivated(QMdiSubWindow* w)
{
    if (!w || d->_keepActiveView)
        return;
    auto view = dynamic_cast<MDIView*>(w->widget());
    // A container view (Gui::ViewArea) resolves to its focused embedded
    // child, so the active view is always one commands can work on.
    if (view)
        view = view->activeSubView();
    // Not a view closed and detached from its document, whose sub window
    // is still on its way out (dropActiveWindow, docs/HandsOnQueue.md
    // entry 132)
    if (view && !view->isPassive() && !view->getGuiDocument())
        return;
    if(view == d->activeView)
        return;

    // set active the appropriate window (it needs not to be part of mdiIds, e.g. directly after creation)
    if (view)
    {
        d->activeView = view;
        Application::Instance->viewActivated(view);
    }

    // Even if windowActivated() signal is emitted mdi doesn't need to be a top-level window.
    // This happens e.g. if two windows are top-level and one of them gets docked again.
    // QWorkspace emits the signal then even though the other window is in front.
    // The consequence is that the docked window becomes the active window and not the undocked
    // window on top. This means that all accel events, menu and toolbar actions get redirected
    // to the (wrong) docked window.
    // But just testing whether the view is active and ignore it if not leads to other more serious problems -
    // at least under Linux. It seems to be a problem with the window manager.
    // Under Windows it seems to work though it's not really sure that it works reliably.
    // Result: So, we accept the first problem to be sure to avoid the second one.
    if ( !view /*|| !mdi->isActiveWindow()*/ ) {
        OverlayManager::instance()->refresh();
        return; // either no MDIView or no valid object or no top-level window
    }

    updateActions(true);
}

void MainWindow::onWindowsMenuAboutToShow()
{
    QList<QMdiSubWindow*> windows = d->mdiArea->subWindowList(QMdiArea::CreationOrder);
    QWidget* active = d->mdiArea->activeSubWindow();

    // We search for the 'Std_WindowsMenu' command that provides the list of actions
    CommandManager& cMgr = Application::Instance->commandManager();
    Command* cmd = cMgr.getCommandByName("Std_WindowsMenu");
    QList<QAction*> actions = qobject_cast<ActionGroup*>(cmd->getAction())->actions();

    // do the connection only once
    static bool firstShow = true;
    if (firstShow) {
        firstShow = false;
        QAction* last = actions.isEmpty() ? 0 : actions.last();
        for (const auto & action : actions) {
            if (action == last)
                break; // this is a separator
            connect(action, &QAction::triggered, d->windowMapper, qOverload<>(&QSignalMapper::map));
        }
    }

    int numWindows = std::min<int>(actions.count()-1, windows.count());
    for (int index = 0; index < numWindows; index++) {
        QWidget* child = windows.at(index);
        QAction* action = actions.at(index);
        QString text;
        QString title = child->windowTitle();
        int lastIndex = title.lastIndexOf(QStringLiteral("[*]"));
        if (lastIndex > 0) {
            title = title.left(lastIndex);
            if (child->isWindowModified())
                title = QStringLiteral("%1*").arg(title);
        }
        if (index < 9)
            text = QStringLiteral("&%1 %2").arg(index+1).arg(title);
        else
            text = QStringLiteral("%1 %2").arg(index+1).arg(title);
        action->setText(text);
        action->setVisible(true);
        action->setChecked(child == active);
        d->windowMapper->setMapping(action, child);
    }

    // if less windows than actions
    for (int index = numWindows; index < actions.count(); index++)
        actions[index]->setVisible(false);
    // show the separator
    if (numWindows > 0)
        actions.last()->setVisible(true);
}

void MainWindow::onToolBarMenuAboutToShow()
{
    auto menu = static_cast<QMenu*>(sender());
    menu->clear();
    populateMenu(menu, ToolBarMenu, false);
}

void MainWindow::onDockWindowMenuAboutToShow()
{
    auto menu = static_cast<QMenu*>(sender());
    menu->clear();
    QString shortcutPrefix = QString::fromUtf8(MainWindowParams::getDockableWindowShortcut().c_str());
    shortcutPrefix = shortcutPrefix.trimmed();
    if (!shortcutPrefix.isEmpty()) {
        if (!shortcutPrefix.endsWith(QLatin1Char(',')))
            shortcutPrefix += QStringLiteral(", ");
        else
            shortcutPrefix += QStringLiteral(" ");
    }
    populateMenu(menu, DockWindowMenu, false, shortcutPrefix);
}

void MainWindow::setDockWindowMenu(QMenu* menu)
{
    connect(menu, &QMenu::aboutToShow, this, &MainWindow::onDockWindowMenuAboutToShow);
}

void MainWindow::setToolBarMenu(QMenu* menu)
{
    connect(menu, &QMenu::aboutToShow, this, &MainWindow::onToolBarMenuAboutToShow);
}

void MainWindow::setWindowsMenu(QMenu* menu)
{
    connect(menu, &QMenu::aboutToShow, this, &MainWindow::onWindowsMenuAboutToShow);
}

QList<QWidget*> MainWindow::windows(QMdiArea::WindowOrder order) const
{
    QList<QWidget*> mdis;
    QList<QMdiSubWindow*> wnds = d->mdiArea->subWindowList(order);
    for (const auto & wnd : wnds) {
        // Not a tab whose view is gone before it (MDIView::closeEvent)
        if (QWidget *widget = wnd->widget())
            mdis << widget;
    }
    return mdis;
}

MDIView* MainWindow::activeWindow() const
{
    // each activated window notifies this main window when it is activated
    return d->activeView;
}

void MainWindow::closeEvent (QCloseEvent * e)
{
    Application::Instance->tryClose(e);
    if (e->isAccepted()) {
        // Send close event to all non-modal dialogs
        QList<QDialog*> dialogs = this->findChildren<QDialog*>();
        // It is possible that closing a dialog internally closes further dialogs. Thus,
        // we have to check the pointer before.
        QVector< QPointer<QDialog> > dialogs_ptr;
        for (const auto & dialog : dialogs) {
            dialogs_ptr.append(dialog);
        }
        for (auto & it : dialogs_ptr) {
            if (!it.isNull())
                it->close();
        }
        QList<MDIView*> mdis = this->findChildren<MDIView*>();
        // Force to close any remaining (passive) MDI child views
        for (auto & mdi : mdis) {
            mdi->hide();
            mdi->deleteLater();
        }

        if (Workbench* wb = WorkbenchManager::instance()->active())
            wb->removeTaskWatcher();

        Q_EMIT  mainWindowClosed();
        d->activityTimer->stop();

        saveWindowSettings();

        // https://forum.freecad.org/viewtopic.php?f=8&t=67748
        // When the session manager jumps in it can happen that the closeEvent()
        // function is triggered twice and for the second call the main window might be
        // invisible. In this case the window settings shouldn't be saved.
        // 
        // Setting _restoring = true will prevent saveWindowSettings() to actually save the states
        d->_restoring = true;

        delete d->assistant;
        d->assistant = nullptr;

        // See createMimeDataFromSelection
        QVariant prop = this->property("x-documentobject-file");
        if (!prop.isNull()) {
            Base::FileInfo fi((const char*)prop.toByteArray());
            if (fi.exists())
                fi.deleteFile();
        }

        if (this->property("QuitOnClosed").isValid()) {
            QApplication::closeAllWindows();
            qApp->quit(); // stop the event loop
        }
    }
}

namespace {

/*! The button a folded title bar menu hides behind: the application logo, and
 * beside it the three bars that say a menu opens from here.
 *
 * Those three bars are the whole reason for a custom widget. Without them the
 * button is a logo, a logo is a brand mark rather than a control, and a menu
 * bar that has turned into one reads as a menu bar that has gone missing --
 * which is exactly how the first version of this was reported. They are painted
 * rather than set as text or a second icon, so they follow the palette without
 * being recomposed on every theme change and cannot come out as the empty box
 * a font with no U+2630 would give.
 *
 * Resting the pointer on it opens the menu, so it can also be found by sweeping
 * the mouse along the title bar rather than by reading the mark.
 */
class TitleBarMenuButton: public QPushButton
{
public:
    explicit TitleBarMenuButton(QWidget *parent)
        : QPushButton(parent)
        , logo(BitmapFactory().iconFromTheme("freecad"))
    {
        setObjectName(QStringLiteral("titleBarLogo"));
        setFlat(true);
        setCursor(Qt::PointingHandCursor);
        // Every sheet gives QPushButton a least width, for the sake of
        // dialog buttons, and the style writes it over this button's own
        // size each time it polishes it: 80 px and the sheet's margins where
        // 50 were asked for. The logo and the bars are painted at the
        // button's left, so nothing of the button seemed to move -- the tool
        // bar docked after it did, further and closer by which of the two
        // had the last word (docs/HandsOnQueue.md entry 110). This button's
        // own rule takes that width off it, and the size is its hint.
        setStyleSheet(QStringLiteral("#titleBarLogo { min-width: 0px; }"));
        setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Fixed);
        pinSize();

        // Long enough that crossing the button on the way somewhere else does
        // not open anything, short enough to feel like the button reacting.
        hoverTimer.setSingleShot(true);
        hoverTimer.setInterval(250);
        connect(&hoverTimer, &QTimer::timeout, this, [this]() {
            if (!underMouse()) {
                return;
            }
            if (auto *bar = qobject_cast<FoldableMenuBar *>(parentWidget())) {
                if (!bar->isExpanded()) {
                    // Set here rather than where the bar is installed: the bar
                    // does not exist yet when this button is built, and the
                    // parameter can be changed while the program runs.
                    bar->setClickGuard(clickGuardInterval());
                    bar->setExpanded(true);
                }
            }
        });
    }

protected:
    void paintEvent(QPaintEvent *e) override
    {
        // The base class paints the background and frame the stylesheet asks
        // for. It has neither icon nor text to draw, so everything visible
        // below is ours.
        QPushButton::paintEvent(e);

        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);

        const int top = (height() - logoSize) / 2;
        logo.paint(&painter, QRect(margin, top, logoSize, logoSize));

        // Three bars in whatever colour the theme gives button text, dimmed
        // until the mouse is over the button: this is a hint, not a control of
        // its own.
        QColor ink = palette().buttonText().color();
        ink.setAlphaF(isDown() || underMouse() ? 1.0F : 0.65F);
        painter.setPen(QPen(ink, barThickness, Qt::SolidLine, Qt::RoundCap));

        const qreal x = margin + logoSize + margin;
        const qreal middle = height() / 2.0;
        for (int row = -1; row <= 1; ++row) {
            const qreal y = middle + row * barSpacing;
            painter.drawLine(QPointF(x, y), QPointF(x + barsWidth, y));
        }
    }

    void enterEvent(QEnterEvent *e) override
    {
        QPushButton::enterEvent(e);
        hoverTimer.start();
        update();  // the bars brighten under the mouse

        // Read off the command rather than written here, so the button says
        // what the keyboard way in says -- including the shortcut, which is
        // the whole reason a folded menu is still reachable without the
        // mouse. Asked for on every hover because the user can rebind it, and
        // because the command does not exist yet when this button is built.
        if (auto *cmd = Application::Instance->commandManager()
                            .getCommandByName("Std_ShowMenuBar")) {
            setToolTip(Action::commandToolTip(cmd));
        }
    }

    void leaveEvent(QEvent *e) override
    {
        QPushButton::leaveEvent(e);
        hoverTimer.stop();
        update();
    }

    bool event(QEvent *e) override
    {
        const bool res = QPushButton::event(e);
        switch (e->type()) {
        case QEvent::Polish:
        case QEvent::StyleChange:
        case QEvent::ParentChange:
        case QEvent::Show:
            // Every sheet here gives QPushButton a min-width, for the sake of
            // dialog buttons, and applying one has QStyleSheetStyle write that
            // over the size this button fixed for itself in the constructor.
            // 80px where 50 was asked for: the logo and the bars end up adrift
            // at one end of a button twice the width of what it draws. The
            // size is asked for again here, after the sheet has had its say
            // -- at a first polish too, which comes with no style change.
            pinSize();
            break;
        default:
            break;
        }
        return res;
    }

    QSize sizeHint() const override
    {
        return {3 * margin + logoSize + barsWidth, 35};  // NOLINT(*-magic-numbers)
    }

    QSize minimumSizeHint() const override
    {
        return sizeHint();
    }

private:
    /// The room the logo and the three bars beside it need, and no more. See
    /// changeEvent() for why this is not only set once.
    void pinSize()
    {
        setFixedSize(3 * margin + logoSize + barsWidth, 35);  // NOLINT(*-magic-numbers)
    }

    /*! How long the menu this button opens on hover ignores a click on the
     * button, in milliseconds. 0 in the parameter turns the guard off.
     *
     * The pointer coming to rest here is enough to open the menu, and the
     * click that often follows out of habit would land on a button that now
     * shuts the menu it was aimed at opening.
     */
    static int clickGuardInterval()
    {
        return static_cast<int>(MainWindowParams::getTitleBarMenuClickGuard());  // NOLINT
    }

    static constexpr int logoSize = 24;
    static constexpr int barsWidth = 11;
    static constexpr int margin = 5;
    static constexpr qreal barSpacing = 3.5;
    static constexpr qreal barThickness = 1.4;

    QIcon logo;
    QTimer hoverTimer;
};

}  // namespace

void MainWindow::setupTitleBarMenu()
{
    // Let the stylesheets tell the backends apart -- the generic one draws its
    // own close button and wants the red hover, the others do not. The kit
    // itself never sets this, so the selector upstream's stylesheet uses would
    // match nothing without it.
    setProperty("backend", isCustomTitleBar() ? backendName() : QString());

    if (!isCustomTitleBar()) {
        return;
    }
    if (backendName().startsWith(QLatin1String("mac"))) {
        // The mac backend keeps the system menu bar at the top of the screen,
        // so there is nothing in the title bar to fold.
        return;
    }

    if (!foldTitleBarMenu()) {
        // nullptr asks the kit for the platform default, which lays the menu
        // bar out inline in the title bar.
        setMenuIntegration(nullptr);
        if (d->titleBarLogo) {
            d->titleBarLogo->hide();
        }
        return;
    }

    if (!d->titleBarLogo) {
        auto logo = new TitleBarMenuButton(this);
        // Until the first hover replaces it with the command's own, see
        // TitleBarMenuButton::enterEvent().
        logo->setToolTip(tr("Show the menu"));
        d->titleBarLogo = logo;
    }
    // FoldableMenuIntegration::uninstall() hands the brand widget back with no
    // parent at all, so take ownership again before passing it on.
    d->titleBarLogo->setParent(this);

    setMenuIntegration(new FoldableMenuIntegration(d->titleBarLogo, this));
}

bool MainWindow::foldTitleBarMenu() const
{
    return MainWindowParams::getFoldTitleBarMenu();
}

void MainWindow::setFoldTitleBarMenu(bool enable)
{
    if (enable == foldTitleBarMenu()) {
        return;
    }
    MainWindowParams::setFoldTitleBarMenu(enable);
    setupTitleBarMenu();
}

bool MainWindow::activateMenuBar()
{
    QMenuBar *bar = menuBar();
    if (!bar || !bar->isVisible()) {
        return false;
    }

    // Everything below is Qt's own keyboard handling, reached the way the Alt
    // key reaches it. Nothing here knows about folding: a folded bar is a
    // clipped bar, and it unfolds itself when the focus lands on it.
    if (d->watchedMenuBar != bar) {
        d->watchedMenuBar = bar;
        // hovered() is every way a top-level menu is singled out -- the arrow
        // keys, a letter, the mouse passing along the row -- which is what
        // makes it the record of where the menu bar was left.
        connect(bar, &QMenuBar::hovered, this, [this](QAction *action) {
            if (action && action->menu()) {
                d->lastMenuBarAction = action;
            }
        });
    }

    QAction *first = nullptr;
    for (auto *action : bar->actions()) {
        if (action->isVisible() && action->isEnabled() && !action->isSeparator()) {
            first = action;
            break;
        }
    }
    if (!first) {
        return false;
    }

    // Back to the menu last used, unless it left with the workbench that put
    // it there.
    QAction *target = d->lastMenuBarAction;
    if (!target || !target->isVisible() || !target->isEnabled()
        || !bar->actions().contains(target)) {
        target = first;
    }

    bar->setFocus(Qt::MenuBarFocusReason);
    // The bar needs a current item -- the one Left and Right move from, and
    // the one a menu bar with nothing current would ignore them for -- and
    // setActiveAction() is the only way to give it one. It opens that item's
    // menu as well, which is not wanted: an open menu holds the keyboard, so
    // Alt+E and the letter keys would no longer reach the rest of the row.
    // Escape is how that menu is put away without giving up the row, so it is
    // how it is put away here. What is left is where the Alt key leaves it:
    // one menu highlighted, nothing open.
    bar->setActiveAction(target);
    if (QMenu *menu = target->menu(); menu && menu->isVisible()) {
        QKeyEvent escape(QEvent::KeyPress, Qt::Key_Escape, Qt::NoModifier);
        QCoreApplication::sendEvent(menu, &escape);
    }
    return true;
}

bool MainWindow::titleBarToolBars() const
{
    return MainWindowParams::getTitleBarToolBars();
}

namespace
{
// How long a window is given to arrive in a state it was just asked into,
// before the next step of a title bar switch is taken. See
// MainWindow::applyTitleBarParams().
constexpr int TitleBarSwitchSettle = 100;
}  // namespace

void MainWindow::applyTitleBarParams()
{
    const bool custom = MainWindowParams::getCustomTitleBar();

#if defined(FC_OS_WIN32) || defined(FC_OS_LINUX)
    // The frame of a maximized window is not changed in place. On Windows the
    // switch recreates the window, and one recreated while maximized is left
    // with two accounts of where its client area is: Windows has it on the
    // work area, (0,0) 1920x1040, and Qt keeps it at (-8,8) 1936x1040.
    // Sixteen pixels of title bar hang off the right edge with the window
    // buttons, every widget answers the pointer 8px from where it is drawn --
    // the folded menu does not open under it -- and the normal placement the
    // window later returns to is above the top of the screen, further up
    // with every switch. Nothing asked of the window afterwards reconciles
    // the two short of leaving the maximized state, so it is left first: the
    // switch runs on a window in the normal state, a turn of the event loop
    // later so that Qt has heard where that is, and the window is maximized
    // again once the new frame has settled. A theme or a preference pack is
    // what usually gets here, with the window maximized more often than not.
    //
    // On X11 the window is recreated as well, and a window manager that meets
    // one maximized from its start takes that size for its normal one: GNOME's
    // left it as large as the screen when it was no longer maximized (1348).
    if (custom != isCustomTitleBar() && isVisible() && isMaximized()) {
        d->titleBarRemaximize = true;
        showNormal();
        d->titleBarTimer.start(TitleBarSwitchSettle);
        return;
    }
#endif
    // Only ever asked of the title bar that exists: with the platform's there
    // is nowhere to put the toolbar, and false is also what puts it back.
    const bool inTitleBar = custom && titleBarToolBars();
    auto toolBars = ToolBarManager::getInstance();

    // Nothing that happens below is the user's doing, and it has to be said so
    // for the whole swap rather than around each move. setCustomTitleBar()
    // reparents the two menu-bar areas, which hides every toolbar sitting in
    // one; onToggleToolBar reads that as the toolbar having been switched off
    // and writes it to BaseApp/MainWindow/ToolBars, where it stays. A few
    // theme switches were enough to record all twelve as off and empty the
    // window. This is the flag onToggleToolBar and saveWindowSettings already
    // honour for the same reason.
    Base::StateLocker restoring(d->_restoring);

    // Emptying happens before the swap and filling after it, both for the same
    // reason: the two areas are only intact while the title bar hosting them
    // is. setCustomTitleBar() reparents and hides them on the way through, so
    // a toolbar taken out afterwards is read mid-teardown -- it comes back
    // hidden, because everything looks hidden at that point.
    if (toolBars && !inTitleBar) {
        toolBars->setTitleBarToolBars(false);
    }
    setCustomTitleBar(custom);
    if (toolBars && inTitleBar) {
        toolBars->setTitleBarToolBars(true);
    }

    // Std_ViewTitleBar asks through the parameter, and shows what came of it.
    if (auto cmd = Application::Instance->commandManager().getCommandByName("Std_ViewTitleBar")) {
        if (auto action = cmd->getAction()) {
            action->setChecked(isCustomTitleBar(), true);
        }
    }

    if (d->titleBarRemaximize) {
        d->titleBarRemaximize = false;
        QTimer::singleShot(TitleBarSwitchSettle, this, [this]() {
            if (isVisible() && !isMinimized()) {
                showMaximized();
            }
        });
    }
}

void MainWindow::setCustomTitleBar(bool enable)
{
    if (enable == isCustomTitleBar()) {
        return;
    }

    // None of what follows is the user's doing, and the swap hides widgets on
    // its way through. FilterStatusBar answers a hidden status bar with
    // saveWindowSettings(), which would write the transient hide out as the
    // setting -- the same trap the toolbar areas are in, described in
    // applyTitleBarParams(). Set here rather than only there because
    // Std_ViewTitleBar calls this directly.
    Base::StateLocker restoring(d->_restoring);

    // The two menu-bar toolbar areas live inside whichever title bar is in
    // charge, and setMode() deletes the one it is replacing -- a child of a
    // deleted widget goes with it. Park them on the window across the swap.
    auto toolBars = ToolBarManager::getInstance();
    if (toolBars) {
        toolBars->detachMenuBarAreas();
    }

    // Both directions run through setWindowFlags, and Qt hides a window whose
    // flags change. setMode() puts the window itself back, but the status bar
    // comes out of it *explicitly* hidden, so re-showing the parent does not
    // bring it back -- and it stayed gone for good, surviving both a swap back
    // to the platform title bar and every later start, because the hide had by
    // then been saved as StatusBar=false.
    //
    // isHidden(), not isVisible(): only the explicit flag says what the user
    // asked for. A status bar that is merely waiting on a window not shown yet
    // -- which is where this stands when applyTitleBarParams() runs at startup
    // -- reads as invisible, and restoring *that* would hide it for real.
    const bool statusBarHidden = statusBar()->isHidden();

    // Hidden and shown again, the MDI area activates no sub window and then
    // each one it shows, the last not always the one worked in: on the Mac
    // the Light and Classic looks left the Start page the active view, and
    // a task panel open for the view worked in went out of sight with its
    // dialog deactivated (register 661). Nothing is activated on the way,
    // the sub window worked in is given back, and the keyboard with it.
    {
        // The active view's own when the area has none active: it is what
        // the active view stays, and the area must agree with it after
        QPointer<QMdiSubWindow> activeSub = d->mdiArea->activeSubWindow();
        for (QWidget* w = d->activeView; !activeSub && w; w = w->parentWidget())
            activeSub = qobject_cast<QMdiSubWindow*>(w);
        Base::StateLocker keeping(d->_keepActiveView);
        ViewArea::FocusHold keepFocus;
#ifdef FC_OS_LINUX
        // On X11 the window is placed by its content, and the platform's frame
        // goes around that: above the upper edge the window had with a title
        // bar of ours, which is content. It went up by one title bar with
        // every switch there and back (register 1430). Its upper left corner
        // is asked for again once the frame is there. Not on Wayland, where no
        // window says where it is.
        const bool keepCorner = !enable && isVisible() && !isMaximized() && !isFullScreen()
            && !isMinimized() && QGuiApplication::platformName() == QLatin1String("xcb");
        const QPoint corner = geometry().topLeft();
#endif
        setMode(enable ? Mode::Custom : Mode::Native);
#ifdef FC_OS_LINUX
        if (keepCorner) {
            // Before applyTitleBarParams() maximizes the window again: its
            // timer is started after this one.
            QTimer::singleShot(TitleBarSwitchSettle, this, [this, corner]() {
                if (!isCustomTitleBar() && !isMaximized() && !isFullScreen() && !isMinimized()) {
                    move(corner);
                }
            });
        }
#endif
        if (activeSub && d->mdiArea->activeSubWindow() != activeSub)
            d->mdiArea->setActiveSubWindow(activeSub);
    }

    statusBar()->setVisible(!statusBarHidden);

    // setMode() installs the kit's own inline integration; swap in ours.
    setupTitleBarMenu();

    if (toolBars) {
        toolBars->relocateMenuBarAreas();
        // Toolbars in the two areas are sized against the title bar they are
        // in -- full size in ours, shrunk to menu-text height in the
        // platform's -- so the swap changes what they should be.
        toolBars->setupToolBarIconSize();
    }

    d->hGrp->SetBool("CustomTitleBar", enable);
}

void MainWindow::showEvent(QShowEvent* e)
{
    std::clog << "Show main window" << std::endl;
    CustomTitleBarWindow::showEvent(e);
    ViewWorkbench::start();
    ViewWorkbench::later();
}

void MainWindow::hideEvent(QHideEvent* e)
{
    std::clog << "Hide main window" << std::endl;
    CustomTitleBarWindow::hideEvent(e);
}

void MainWindow::processMessages(const QList<QByteArray> & msg)
{
    // handle all the messages to open files
    try {
        WaitCursor wc;
        std::list<std::string> files;
        QByteArray action("OpenFile:");
        for (const auto & it : msg) {
            if (it.startsWith(action))
                files.emplace_back(it.mid(action.size()).constData());
        }
        const OpenedByUser byUser;
        files = App::Application::processFiles(files);
        for (const auto & file : files) {
            QString filename = QString::fromUtf8(file.c_str(), file.size());
            FileDialog::setWorkingDirectory(filename);
        }
    }
    catch (const Base::SystemExitException&) {
    }
}

void MainWindow::delayedStartup()
{
    // automatically run unit tests in Gui
    if (App::Application::Config()["RunMode"] == "Internal") {
        QTimer::singleShot(1000, this, []{
            try {
                Base::Interpreter().runString(
                    "import sys\n"
                    "import FreeCAD\n"
                    "import QtUnitGui\n\n"
                    "testCase = FreeCAD.ConfigGet(\"TestCase\")\n"
                    "QtUnitGui.addTest(testCase)\n"
                    "QtUnitGui.setTest(testCase)\n"
                    "result = QtUnitGui.runTest()\n"
                    "sys.stdout.flush()\n"
                    "sys.exit(0 if result else 1)");
            }
            catch (const Base::SystemExitException& e) {
                // Not thrown on: through the timer's Qt frames it aborts the
                // program, and the lock file stays (docs/WorkerProcess.md sec 51)
                GUIApplication::exitWith(e);
            }
            catch (const Base::Exception& e) {
                e.ReportException();
            }
        });
        return;
    }

    // processing all command line files
    try {
        std::list<std::string> files = App::Application::getCmdLineFiles();
        const OpenedByUser byUser;
        files = App::Application::processFiles(files);
        for (const auto & file : files) {
            QString filename = QString::fromUtf8(file.c_str(), file.size());
            FileDialog::setWorkingDirectory(filename);
        }
    }
    catch (const Base::SystemExitException& e) {
        // A file's sys.exit(), handed on as the test run's above is
        GUIApplication::exitWith(e);
        return;
    }

    const std::map<std::string,std::string>& cfg = App::Application::Config();
    auto it = cfg.find("StartHidden");
    if (it != cfg.end()) {
        QApplication::quit();
        return;
    }

    // TODO: Check for deprecated settings
    Application::Instance->checkForDeprecatedSettings();

    // Create new document?
    if (App::DocumentParams::getCreateNewDoc()) {
        if (App::GetApplication().getDocuments().empty()){
            Application::Instance->commandManager().runCommandByName("Std_New");
        }
    }

    if (App::DocumentParams::getRecoveryEnabled()) {
        Application::Instance->checkForPreviousCrashes();
    }

    // Bring the MCP debug console server back up if it was left enabled. Routed
    // through the command so the Tools menu action, the remembered parameter and
    // the server itself cannot drift apart. FC_MCP_PORT overrides for this
    // session: a port starts it there without being remembered, 0 keeps it off.
    if (Command* cmd = Application::Instance->commandManager().getCommandByName("Std_MCPServer")) {
        if (qEnvironmentVariableIsEmpty("FC_MCP_PORT")) {
            if (App::DocumentParams::getMCPServerAutoStart())
                cmd->invoke(1);
        }
        else if (qEnvironmentVariableIntValue("FC_MCP_PORT") > 0) {
            cmd->invoke(2);
        }
        else if (Action* action = cmd->getAction()) {
            action->setChecked(false, true);
        }
    }
}

void MainWindow::appendRecentFile(const QString& filename)
{
    auto recent = this->findChild<RecentFilesAction *>
        (QStringLiteral("recentFiles"));
    if (recent) {
        recent->appendFile(filename);
    }
}

void MainWindow::appendRecentMacro(const QString& filename)
{
    auto recent = this->findChild<RecentMacrosAction *>
        (QStringLiteral("recentMacros"));
    if (recent) {
        recent->appendFile(filename);
    }
}

void MainWindow::updateActions(bool delay)
{
    //make it safe to call before the main window is actually created
    if (!instance)
        return;

    if (!d->activityTimer->isActive()) {
        // If for some reason updateActions() is called from a worker thread
        // we must avoid to directly call QTimer::start() because this leaves
        // the whole application in a weird state
        if (d->activityTimer->thread() != QThread::currentThread()) {
            QMetaObject::invokeMethod(d->activityTimer, "start", Qt::QueuedConnection,
                Q_ARG(int, 150));
        }
        else {
            d->activityTimer->start(150);
        }
    }
    else if (delay) {
        if (!d->actionUpdateDelay)
            d->actionUpdateDelay = 1;
    }
    else {
        d->actionUpdateDelay = -1;
    }
}

void MainWindow::_updateActions()
{
    // Not while a document restores. testActive() asks every command, and on
    // a 17800-object document one pass took ~765 ms; each new object re-arms
    // this timer, so a load's progress pumps ran it about once a second --
    // 14 s of MiSTer's 18 s object creation pass. Nothing a command could do
    // is allowed mid-restore anyway (Document::checkUserEdit). The timer is
    // left running, so the pass happens on the first tick after the restore.
    if (App::GetApplication().isRestoring())
        return;
    if (isVisible() && d->actionUpdateDelay <= 0) {
        FC_LOG("update actions");
        d->activityTimer->stop();
        Application::Instance->commandManager().testActive();
        updateEditHints();
    }
    d->actionUpdateDelay = 0;
}

void MainWindow::updateEditorActions()
{
    Command* cmd = nullptr;
    CommandManager& mgr = Application::Instance->commandManager();

    cmd = mgr.getCommandByName("Std_Cut");
    if (cmd) cmd->testActive();

    cmd = mgr.getCommandByName("Std_Copy");
    if (cmd) cmd->testActive();

    cmd = mgr.getCommandByName("Std_Paste");
    if (cmd) cmd->testActive();

    cmd = mgr.getCommandByName("Std_Undo");
    if (cmd) cmd->testActive();

    cmd = mgr.getCommandByName("Std_Redo");
    if (cmd) cmd->testActive();
}

void MainWindow::switchToTopLevelMode()
{
    QList<QDockWidget*> dw = this->findChildren<QDockWidget*>();
    for (auto & it : dw) {
        it->setParent(nullptr, Qt::Window);
        it->show();
    }
    QList<QWidget*> mdi = getMainWindow()->windows();
    for (auto & it : mdi) {
        it->setParent(nullptr, Qt::Window);
        it->show();
    }
}

void MainWindow::switchToDockedMode()
{
    // Search for all top-level MDI views
    QWidgetList toplevel = QApplication::topLevelWidgets();
    for (const auto & it : toplevel) {
        auto view = qobject_cast<MDIView*>(it);
        if (view)
            view->setCurrentViewMode(MDIView::Child);
    }
}

void MainWindow::loadWindowSettings()
{
#if QT_VERSION < QT_VERSION_CHECK(5,14,0)
    QRect rect = QApplication::desktop()->availableGeometry(this);
#else
    QRect rect = this->screen()->availableGeometry();
#endif

    // All of it is in the parameters. The defaults used to come from a
    // "Qt<major>.<minor>" group of Qt's native settings, the place these
    // were kept before the parameters; what an account still has there is
    // taken over once (Gui::Application, importQtSettingsOnce), and the
    // program reads and writes the native store nowhere else.
    QPoint pos = this->pos();
    QSize size = rect.size();
    bool max = false;
    bool showStatusBar = true;
    QByteArray windowState;

    std::string geometry = d->hGrp->GetASCII("Geometry");
    std::istringstream iss(geometry);
    int x,y,w,h;
    if (iss >> x >> y >> w >> h) {
        pos = QPoint(x,y);
        size = QSize(w,h);
    }
    max = d->hGrp->GetBool("Maximized", max);
    showStatusBar = d->hGrp->GetBool("StatusBar", showStatusBar);
    std::string wstate = d->hGrp->GetASCII("MainWindowState");
    if (wstate.size())
        windowState = QByteArray::fromBase64(wstate.c_str());

    x = std::max<int>(rect.left(), std::min<int>(rect.left()+rect.width()/2, pos.x()));
    y = std::max<int>(rect.top(), std::min<int>(rect.top()+rect.height()/2, pos.y()));
    w = std::min<int>(rect.width(), size.width());
    h = std::min<int>(rect.height(), size.height());

    this->move(x, y);
    this->resize(w, h);

    Base::StateLocker guard(d->_restoring);

    d->restoreWindowState(windowState);
    std::clog << "Main window restored" << std::endl;

    if (max)
        showMaximized();
    else {
        // It seems that X window can't really show normal if the window hasn't
        // been shown before, or may be because of some other reason. The work
        // around here is to use _showNormal to set a time interval, within
        // which is the window is maximized (by some unknown force), we change
        // it back to normal.
        // Not on macOS: nothing maximizes a window there on its own, but one
        // that fills the free screen counts as maximized, and changed back it
        // went to 640x519: so a new profile opened, and stored that size for
        // the next start (register 1160).
#ifndef Q_OS_MACOS
        d->_showNormal = QTime::currentTime().addSecs(1);
#endif
        showNormal();
    }
    statusBar()->setVisible(showStatusBar);

    ToolBarManager::getInstance()->restoreState();
    // A profile from before the custom title bar held File and Edit gets them
    // there once, beside the workbench toolbar it already holds.
    ToolBarManager::getInstance()->upgradeTitleBarToolBars();
    std::clog << "Toolbars restored" << std::endl;

    OverlayManager::instance()->restore();
    DockWindowManager::instance()->layoutRestored();
}

bool MainWindow::isRestoringWindowState() const
{
    return d->_restoring;
}

void MainWindowP::restoreWindowState(const QByteArray &windowState)
{
    if (windowState.isEmpty())
        return;

    Base::StateLocker guard(_restoring);

    // tmp. disable the report window to suppress some bothering warnings
    if (Base::Console().IsMsgTypeEnabled("ReportOutput", Base::ConsoleSingleton::MsgType_Wrn)) {
        Base::Console().SetEnabledMsgType("ReportOutput", Base::ConsoleSingleton::MsgType_Wrn, false);
        getMainWindow()->restoreState(windowState);
        Base::Console().SetEnabledMsgType("ReportOutput", Base::ConsoleSingleton::MsgType_Wrn, true);
    } else
        getMainWindow()->restoreState(windowState);

    Base::ConnectionBlocker block(connParam);
    // as a notification for user code on window state restore
    hGrp->SetBool("WindowStateRestored", !hGrp->GetBool("WindowStateRestored", false));
}

void MainWindow::saveWindowSettings(bool canDelay)
{
    if (isRestoringWindowState())
        return;

    if (canDelay) {
        d->saveStateTimer.start(100);
        return;
    }

    // (The old "Qt<major>.<minor>" group of Qt's native settings used to be
    // removed here, at every save: a write to the account's registry key,
    // plist or ~/.config file at every exit, whatever user home the run had.
    // The program does not write the native store any more.)
    Base::ConnectionBlocker block(d->connParam);
    d->hGrp->SetBool("Maximized", this->isMaximized());
    d->hGrp->SetBool("StatusBar", this->statusBar()->isVisible());
    d->hGrp->SetASCII("MainWindowState", this->saveState().toBase64().constData());

    std::ostringstream ss;
    QRect rect(this->pos(), this->size());
    ss << rect.left() << " " << rect.top() << " " << rect.width() << " " << rect.height();
    d->hGrp->SetASCII("Geometry", ss.str().c_str());

    DockWindowManager::instance()->saveState();
    OverlayManager::instance()->save();
    ToolBarManager::getInstance()->saveState();
}

void MainWindow::startSplasher()
{
    // startup splasher
    // when running in verbose mode no splasher
    if (!(App::Application::Config()["Verbose"] == "Strict") &&
         (App::Application::Config()["RunMode"] == "Gui")) {
        ParameterGrp::handle hGrp = App::GetApplication().GetUserParameter().
            GetGroup("BaseApp")->GetGroup("Preferences")->GetGroup("General");
        // first search for an external image file
        if (GeneralParams::getShowSplasher()) {
            d->splashscreen = new SplashScreen(this->splashImage());

            if (!GeneralParams::getShowSplasherMessages()) {
                d->splashscreen->setShowMessages(false);
            }

            d->splashscreen->show();
        }
        else {
            d->splashscreen = nullptr;
        }
    }
}

void MainWindow::stopSplasher()
{
    if (d->splashscreen) {
        d->splashscreen->finish(this);
        delete d->splashscreen;
        d->splashscreen = nullptr;
    }
}

QPixmap MainWindow::aboutImage() const
{
    // See if we have a custom About screen image set
    QPixmap about_image;
    QFileInfo fi(QStringLiteral("images:about_image.png"));
    if (fi.isFile() && fi.exists())
        about_image.load(fi.filePath(), "PNG");

    std::string about_path = App::Application::Config()["AboutImage"];
    if (!about_path.empty() && about_image.isNull()) {
        QString path = QString::fromUtf8(about_path.c_str());
        if (QDir(path).isRelative()) {
            QString home = QString::fromStdString(App::Application::getHomePath());
            path = QFileInfo(QDir(home), path).absoluteFilePath();
        }
        about_image.load(path);

        // Now try the icon paths
        if (about_image.isNull()) {
            about_image = Gui::BitmapFactory().pixmap(about_path.c_str());
        }
    }

    return about_image;
}

/**
 * Displays a warning about this being a developer build. Designed for display in the Splashscreen.
 * \param painter The painter to draw the warning into
 * \param startPosition The painter-space coordinates to start the warning box at.
 * \param maxSize The maximum extents for the box that is drawn. If the text exceeds this size it
 * will be scaled down to fit.
 * \note The text string is translatable, so its length is somewhat unpredictable. It is always
 * displayed as two lines, regardless of the length of the text (e.g. no wrapping is done). Only the
 * width is considered, the height simply follows from the font size.
 */
void MainWindow::renderDevBuildWarning(
    QPainter &painter,
    const QPoint startPosition,
    const QSize maxSize,
    int wrapWidth)
{
    // Create a background box that fades out the artwork for better legibility
    QColor fader (Qt::black);
    constexpr float halfDensity (0.5);
    fader.setAlphaF(halfDensity);
    QBrush fillBrush(fader, Qt::BrushStyle::SolidPattern);
    painter.setBrush(fillBrush);

    // Construct the lines of text and figure out how much space they need
    const auto devWarningLine1 = tr("WARNING: This is a development version.");
    const auto devWarningLine2 = tr("Please do not use it in a production environment.");
    QFontMetrics fontMetrics(painter.font()); // Try to use the existing font
    int padding = QtTools::horizontalAdvance(fontMetrics, QLatin1String("M")); // Arbitrary
    int line1Width = QtTools::horizontalAdvance(fontMetrics, devWarningLine1);
    int line2Width = QtTools::horizontalAdvance(fontMetrics, devWarningLine2);
    int boxWidth = std::max(line1Width,line2Width) + 2 * padding;
    int lineHeight = fontMetrics.lineSpacing();
    if (boxWidth > maxSize.width()) {
        // Especially if the text was translated, there is a chance that using the existing font
        // will exceed the width of the Splashscreen graphic. Resize down so that it fits, no matter
        // how long the text strings are.
        float reductionFactor = static_cast<float>(maxSize.width()) / static_cast<float>(boxWidth);
        int newFontSize = static_cast<int>(painter.font().pointSize() * reductionFactor);
        padding *= reductionFactor;
        QFont newFont = painter.font();
        newFont.setPointSize(newFontSize);
        painter.setFont(newFont);
        lineHeight = painter.fontMetrics().lineSpacing();
        boxWidth = maxSize.width();
    }

    // A picture with art beside the version leaves the warning less room:
    // in the same font, each line breaks between words where it would not fit
    QStringList lines {devWarningLine1, devWarningLine2};
    if (wrapWidth > 0 && boxWidth > wrapWidth) {
        const QFontMetrics metrics(painter.font());
        const int room = wrapWidth - 2 * padding;
        QStringList wrapped;
        int textWidth = 0;
        for (const QString& line : lines) {
            QString current;
            for (const QString& word : line.split(QLatin1Char(' '), Qt::SkipEmptyParts)) {
                const QString longer = current.isEmpty() ? word : current + QLatin1Char(' ') + word;
                if (!current.isEmpty() && QtTools::horizontalAdvance(metrics, longer) > room) {
                    wrapped.append(current);
                    current = word;
                }
                else {
                    current = longer;
                }
            }
            if (!current.isEmpty())
                wrapped.append(current);
        }
        for (const QString& line : wrapped)
            textWidth = std::max(textWidth, QtTools::horizontalAdvance(metrics, line));
        lines = wrapped;
        boxWidth = textWidth + 2 * padding;
    }
    // Two lines are 2.3 line heights: a little room under the last one
    const float lineExpansionFactor = static_cast<float>(lines.size()) + 0.3F;
    int boxHeight = static_cast<int>(lineHeight*lineExpansionFactor);

    // Draw the background rectangle and the text
    painter.drawRect(startPosition.x(), startPosition.y(), boxWidth, boxHeight);
    for (int i = 0; i < lines.size(); ++i)
        painter.drawText(startPosition.x()+padding, startPosition.y()+(i+1)*lineHeight, lines[i]);
}

QPixmap MainWindow::splashImage() const
{
    // search in the UserAppData dir as very first
    QPixmap splash_image;
    QFileInfo fi(QStringLiteral("images:splash_image.png"));
    if (fi.isFile() && fi.exists())
        splash_image.load(fi.filePath(), "PNG");

    // if no image was found try the config
    std::string splash_path = App::Application::Config()["SplashScreen"];
    if (splash_image.isNull()) {
        QString path = QString::fromUtf8(splash_path.c_str());
        if (QDir(path).isRelative()) {
            QString home = QString::fromStdString(App::Application::getHomePath());
            path = QFileInfo(QDir(home), path).absoluteFilePath();
        }

        splash_image.load(path);
    }

    // now try the icon paths
    float pixelRatio (1.0);
    if (splash_image.isNull()) {
        if (qApp->devicePixelRatio() > 1.0) {
            // For HiDPI screens, we have a double-resolution version of the splash image
            splash_path += "2x";
            splash_image = Gui::BitmapFactory().pixmap(splash_path.c_str());
            splash_image.setDevicePixelRatio(2.0);
            pixelRatio = 2.0;
        }
        else {
            splash_image = Gui::BitmapFactory().pixmap(splash_path.c_str());
        }
    }

    // include application name and version number
    std::map<std::string,std::string>::const_iterator tc = App::Application::Config().find("SplashInfoColor");
    if (tc != App::Application::Config().end()) {
        QString title = qApp->applicationName();
        QString major   = QString::fromUtf8(App::Application::Config()["BuildVersionMajor"].c_str());
        QString minor   = QString::fromUtf8(App::Application::Config()["BuildVersionMinor"].c_str());
        QString point   = QString::fromUtf8(App::Application::Config()["BuildVersionPoint"].c_str());
        QString suffix  = QString::fromUtf8(App::Application::Config()["BuildVersionSuffix"].c_str());
        QString version = QStringLiteral("%1.%2.%3%4").arg(major, minor, point, suffix);
        QString position, fontFamily;

        std::map<std::string,std::string>::const_iterator te = App::Application::Config().find("SplashInfoExeName");
        std::map<std::string,std::string>::const_iterator tv = App::Application::Config().find("SplashInfoVersion");
        std::map<std::string,std::string>::const_iterator tp = App::Application::Config().find("SplashInfoPosition");
        std::map<std::string,std::string>::const_iterator tf = App::Application::Config().find("SplashInfoFont");
        if (te != App::Application::Config().end())
            title = QString::fromUtf8(te->second.c_str());
        if (tv != App::Application::Config().end())
            version = QString::fromUtf8(tv->second.c_str());
        if (tp != App::Application::Config().end())
            position = QString::fromUtf8(tp->second.c_str());
        if (tf != App::Application::Config().end())
            fontFamily = QString::fromUtf8(tf->second.c_str());

        QPainter painter;
        painter.begin(&splash_image);
        if (!fontFamily.isEmpty()) {
            QFont font = painter.font();
            if (font.fromString(fontFamily))
                painter.setFont(font);
        }

        QFont fontExe = painter.font();
        fontExe.setPointSizeF(20.0);
        QFontMetrics metricExe(fontExe);
        int l = QtTools::horizontalAdvance(metricExe, title);
        if (title == QLatin1String("FreeCAD")) {
            l = 0.0; // "FreeCAD" text is already part of the splashscreen, version goes below it
        }
        int w = splash_image.width();
        int h = splash_image.height();

        QFont fontVer = painter.font();
        fontVer.setPointSizeF(14.0);
        QFontMetrics metricVer(fontVer);
        int v = QtTools::horizontalAdvance(metricVer, version);

        if (l + v + 20 > w) {
            fontExe.setPointSize(18);
            QFontMetrics metricExe(fontExe);
            l = QtTools::horizontalAdvance(metricExe, title);

            fontVer.setPointSize(10);
            QFontMetrics metricVer(fontVer);
            v = QtTools::horizontalAdvance(metricVer, version);
        }

        int x = -1, y = -1;
        QRegularExpression rx(QStringLiteral("(\\d+).(\\d+)"));
        auto match = rx.match(position);
        if (match.hasMatch()) {
            x = match.captured(1).toInt();
            y = match.captured(2).toInt();
        }
        else {
            x = w - (l + v + 10);
            y = h - 20;
        }

        QColor color;
        color.setNamedColor(QString::fromUtf8(tc->second.c_str()));
        if (color.isValid()) {
            painter.setPen(color);
            painter.setFont(fontExe);
            if (title != QLatin1String("FreeCAD")) {
                // FreeCAD's Splashscreen already contains the EXE name, no need to draw it
                painter.drawText(x, y, title);
            }
            painter.setFont(fontVer);
            painter.drawText(x + (l + 5), y, version);
            if (suffix == QLatin1String("dev")) {
                const int lineHeight = metricVer.lineSpacing();
                const int padding {10}; // Distance from the edge of the graphic's bounding box
                QPoint startPosition(padding, y + lineHeight);
                QSize maxSize(w/pixelRatio - 2*padding, lineHeight * 3);
                // A picture that has art beside the version says how wide the
                // warning may be, and the warning takes more lines to fit
                auto ww = App::Application::Config().find("SplashWarningWidth");
                const int wrapWidth =
                    ww != App::Application::Config().end() ? std::stoi(ww->second) : 0;
                MainWindow::renderDevBuildWarning(painter, startPosition, maxSize, wrapWidth);
            }
            painter.end();
        }
    }

    return splash_image;
}

/**
 * Drops the event \a e and tries to open the files.
 */
void MainWindow::dropEvent (QDropEvent* e)
{
    const QMimeData* data = e->mimeData();
    if (data->hasUrls()) {
        // load the files into the active document if there is one, otherwise let create one
        loadUrls(App::GetApplication().getActiveDocument(), data->urls());
    }
    else {
        CustomTitleBarWindow::dropEvent(e);
    }
}

void MainWindow::dragEnterEvent (QDragEnterEvent * e)
{
    // Here we must allow uri drafs and check them in dropEvent
    const QMimeData* data = e->mimeData();
    if (data->hasUrls()) {
        e->accept();
    }
    else {
        e->ignore();
    }
}

static QString _MimeDocObj = QStringLiteral("application/x-documentobject");
static QString _MimeDocObjX = QStringLiteral("application/x-documentobject-x");
static QString _MimeDocObjFile = QStringLiteral("application/x-documentobject-file");
static QString _MimeDocObjXFile = QStringLiteral("application/x-documentobject-x-file");

QMimeData * MainWindow::createMimeDataFromSelection () const
{
    std::vector<App::DocumentObject*> sel;
    std::set<App::DocumentObject*> objSet;
    for(auto &s : Selection().getCompleteSelection()) {
        if(s.pObject && s.pObject->isAttachedToDocument() && objSet.insert(s.pObject).second)
            sel.push_back(s.pObject);
    }
    if(sel.empty())
        return nullptr;

    auto all = App::Document::getDependencyList(sel);
    if (all.size() > sel.size()) {
        DlgObjectSelection dlg(sel,getMainWindow());
        if(dlg.exec()!=QDialog::Accepted)
            return nullptr;
        sel = dlg.getSelections();
        if(sel.empty())
            return nullptr;
    }

    bool hasXLink = App::PropertyXLink::hasXLink(sel);
    // A link into a document never saved is copied as a snapshot of it, written
    // now: the paste may come after the document is gone (docs/LibraryPaths.md
    // sec 12).
    App::PropertyXLink::SnapshotScope snapshots(sel, true);

    unsigned int memsize=1000; // ~ for the meta-information
    for (const auto & it : sel)
        memsize += it->getMemSize();

    // if less than ~10 MB
    bool use_buffer=(memsize < 0xA00000);
    QByteArray res;
    if(use_buffer) {
        try {
            res.reserve(memsize);
        }
        catch (const std::bad_alloc &) {
            use_buffer = false;
        }
    }

    WaitCursor wc;
    QString mime;
    if (use_buffer) {
        mime = hasXLink?_MimeDocObjX:_MimeDocObj;
        Base::ByteArrayOStreambuf buf(res);
        std::ostream str(&buf);
        // need this instance to call MergeDocuments::Save()
        App::Document* doc = sel.front()->getDocument();
        MergeDocuments mimeView(doc);
        doc->exportObjects(sel, str);
    }
    else {
        mime = hasXLink?_MimeDocObjXFile:_MimeDocObjFile;
        static Base::FileInfo fi(App::Application::getTempFileName());
        Base::ofstream str(fi, std::ios::out | std::ios::binary);
        // need this instance to call MergeDocuments::Save()
        App::Document* doc = sel.front()->getDocument();
        MergeDocuments mimeView(doc);
        doc->exportObjects(sel, str);
        str.close();
        res = fi.filePath().c_str();

        // store the path name as a custom property and
        // delete this file when closing the application
        const_cast<MainWindow*>(this)->setProperty("x-documentobject-file", res);
    }

    auto mimeData = new QMimeData();
    mimeData->setData(mime,res);
    return mimeData;
}

bool MainWindow::canInsertFromMimeData (const QMimeData * source) const
{
    if (!source)
        return false;
    return source->hasUrls() ||
        source->hasFormat(_MimeDocObj) || source->hasFormat(_MimeDocObjX) ||
        source->hasFormat(_MimeDocObjFile) || source->hasFormat(_MimeDocObjXFile);
}

bool ClipboardFormats::insertable()
{
    // As canInsertFromMimeData(), hasUrls() being this format
    const QStringList& formats = get();
    return formats.contains(QStringLiteral("text/uri-list")) ||
        formats.contains(_MimeDocObj) || formats.contains(_MimeDocObjX) ||
        formats.contains(_MimeDocObjFile) || formats.contains(_MimeDocObjXFile);
}

namespace {
/// The objects a paste brought go under the selected group, when one is:
/// not an object that was there before, which an Assign (sec 36.4) put in
/// the list in a copy's place.
void groupPasted(App::Document* doc, const std::vector<App::DocumentObject*>& newObj,
                 const std::set<long>& before)
{
    auto grp = Gui::Selection().getSelection(doc->getName(), ResolveMode::OldStyleElement,
                                             /*single*/ true);
    if (grp.size() != 1)
        return;
    Gui::Document* gui = Application::Instance->getDocument(doc);
    if (!gui)
        return;
    std::vector<App::DocumentObject*> brought;
    for (auto o : newObj) {
        if (o && !before.count(o->getID()))
            brought.push_back(o);
    }
    gui->addRootObjectsToGroup(brought, grp.front().pObject);
}
}  // namespace

void MainWindow::insertFromMimeData (const QMimeData * mimeData)
{
    if (!mimeData)
        return;
    bool fromDoc = false;
    QString format;
    if(mimeData->hasFormat(_MimeDocObj))
        format = _MimeDocObj;
    else if(mimeData->hasFormat(_MimeDocObjX)) {
        format = _MimeDocObjX;
    }else if(mimeData->hasFormat(_MimeDocObjFile)) {
        format = _MimeDocObjFile;
        fromDoc = true;
    }else if(mimeData->hasFormat(_MimeDocObjXFile)) {
        format = _MimeDocObjXFile;
        fromDoc = true;
    }else {
        if (mimeData->hasUrls())
            loadUrls(App::GetApplication().getActiveDocument(), mimeData->urls());
        return;
    }

    App::Document* doc = App::GetApplication().getActiveDocument();
    if(!doc) doc = App::GetApplication().newDocument();

    // A document not saved yet takes external links: they keep the full
    // path till its first save.
    if(!fromDoc) {
        QByteArray res = mimeData->data(format);

        std::set<long> before;
        for (auto o : doc->getObjects())
            before.insert(o->getID());
        // The bytes read as often as asking needs them (sec 37.9)
        struct Bytes: std::istream
        {
            explicit Bytes(const QByteArray& data)
                : std::istream(nullptr)
                , buf(data)
            {
                rdbuf(&buf);
            }
            Base::ByteArrayIStreambuf buf;
        };
        std::vector<App::DocumentObject*> newObj;
        std::vector<App::DocumentObject*> origins;
        try {
            // Asked before the "Paste" step opens (sec 36.4, 37.9)
            if (!pasteAsked(doc, [&res]() { return std::make_unique<Bytes>(res); }, "Paste",
                            newObj, &origins))
                return;
        }
        catch (const Base::AbortException&) {
            doc->abortTransaction();
            return;
        }
        catch (const Base::Exception& e) {
            // What was brought goes with the transaction
            doc->abortTransaction();
            e.ReportException();
            return;
        }
        groupPasted(doc, newObj, before);
        // made inside the step of the paste, or by a worker after it as an
        // edit's long recompute is (register 1003)
        const bool later = makePasted(doc, newObj, origins);
        doc->commitTransaction();
        if (later)
            handPastedOver(doc, newObj, origins);
    }
    else {
        QByteArray res = mimeData->data(format);

        std::set<long> before;
        for (auto o : doc->getObjects())
            before.insert(o->getID());
        const Base::FileInfo fi((const char*)res);
        std::vector<App::DocumentObject*> newObj;
        std::vector<App::DocumentObject*> origins;
        try {
            // Asked before the "Paste" step opens (sec 36.4, 37.9)
            if (!pasteAsked(doc,
                            [&fi]() -> std::unique_ptr<std::istream> {
                                return std::make_unique<Base::ifstream>(
                                    fi, std::ios::in | std::ios::binary);
                            },
                            "Paste", newObj, &origins))
                return;
        }
        catch (const Base::AbortException&) {
            doc->abortTransaction();
            return;
        }
        catch (const Base::Exception& e) {
            doc->abortTransaction();
            e.ReportException();
            return;
        }
        groupPasted(doc, newObj, before);
        // made inside the step of the paste, or by a worker after it as an
        // edit's long recompute is (register 1003)
        const bool later = makePasted(doc, newObj, origins);
        doc->commitTransaction();
        if (later)
            handPastedOver(doc, newObj, origins);
    }
}

void MainWindow::setUrlHandler(const QString &scheme, Gui::UrlHandler* handler)
{
    d->urlHandler[scheme] = handler;
}

void MainWindow::unsetUrlHandler(const QString &scheme)
{
    d->urlHandler.remove(scheme);
}

void MainWindow::loadUrls(App::Document* doc, const QList<QUrl>& urls)
{
    QStringList files;
    for (const auto & it : urls) {
        QMap<QString, QPointer<UrlHandler> >::iterator jt = d->urlHandler.find(it.scheme());
        if (jt != d->urlHandler.end() && !jt->isNull()) {
            // delegate the loading to the url handler
            (*jt)->openUrl(doc, it);
            continue;
        }

        QFileInfo info(it.toLocalFile());
        if (info.exists() && info.isFile()) {
            if (info.isSymLink())
                info.setFile(info.symLinkTarget());
            std::vector<std::string> module = App::GetApplication()
                .getImportModules(info.completeSuffix().toUtf8());
            if (module.empty()) {
                module = App::GetApplication()
                    .getImportModules(info.suffix().toUtf8());
            }
            if (!module.empty()) {
                // ok, we support files with this extension
                files << info.absoluteFilePath();
            }
            else {
                Base::Console().Message("No support to load file '%s'\n",
                    (const char*)info.absoluteFilePath().toUtf8());
            }
        }
        else if (it.scheme().toLower() == QStringLiteral("http")) {
            Gui::Dialog::DownloadManager* dm = Gui::Dialog::DownloadManager::getInstance();
            dm->download(dm->redirectUrl(it));
        }
        else if (it.scheme().toLower() == QStringLiteral("https")) {
            QUrl url = it;
            QUrlQuery urlq(url);
            if (urlq.hasQueryItem(QStringLiteral("sid"))) {
                urlq.removeAllQueryItems(QStringLiteral("sid"));
                url.setQuery(urlq);
                url.setScheme(QStringLiteral("http"));
            }
            Gui::Dialog::DownloadManager* dm = Gui::Dialog::DownloadManager::getInstance();
            dm->download(dm->redirectUrl(url));
        }
        else if (it.scheme().toLower() == QStringLiteral("ftp")) {
            Gui::Dialog::DownloadManager::getInstance()->download(it);
        }
    }

    QByteArray docName = doc ? QByteArray(doc->getName()) : qApp->translate("StdCmdNew","Unnamed").toUtf8();
    SelectModule::Dict dict = SelectModule::importHandler(files);
    // load the files with the associated modules
    for (SelectModule::Dict::iterator it = dict.begin(); it != dict.end(); ++it) {
        // if the passed document name doesn't exist the module should create it, if needed
        Application::Instance->importFrom(it.key().toUtf8(), docName, it.value().toUtf8());
    }
}

void MainWindow::childEvent(QChildEvent *e)
{
    if (e->type() == QEvent::ChildAdded) {
        // The parent maybe set in the object constructor, in which case we
        // can't really tell the exact type of the object (i.e. e->child()). So
        // there is no point using qobject_cast to check for QToolBar here.
        ToolBarManager::checkToolBar();
    }
    // A dock widget made with this window for its parent is not one yet when it
    // is added, but is when it is polished. Any dock widget, an addon's too
    if (e->type() == QEvent::ChildAdded || e->type() == QEvent::ChildPolished) {
        if (auto dock = qobject_cast<QDockWidget*>(e->child())) {
            connect(dock, &QDockWidget::topLevelChanged,
                    this, &MainWindow::onDockPlaced, Qt::UniqueConnection);
            connect(dock, &QDockWidget::dockLocationChanged,
                    this, &MainWindow::onDockPlaced, Qt::UniqueConnection);
        }
    }

    CustomTitleBarWindow::childEvent(e);
}

void MainWindow::onDockPlaced()
{
#if QT_VERSION >= QT_VERSION_CHECK(6, 9, 0)
    // Qt marks a widget that becomes a window as one that keeps clear of the
    // unsafe area, a title bar the program draws itself, and leaves the mark
    // when it is docked again. As a tab that is not the chosen one a dock is
    // parked outside of this window, by its size and 500 px up and left, and
    // had a margin of as much there, which the window's layout adds to its
    // least height: the 3D view was left with 74 of 971 px (register 1122).
    // Docked, it is this window's layout that keeps clear of that area
    auto dock = qobject_cast<QDockWidget*>(sender());
    if (dock && !dock->isWindow())
        dock->setAttribute(Qt::WA_ContentsMarginsRespectsSafeArea, false);
#endif
}

QString MainWindow::overrideIcons() const
{
    return d->overrideIcons;
}

void MainWindow::setOverrideIcons(const QString &icons)
{
    d->overrideIcons = icons;
    d->hasOverrideIcons = true;
}

QString MainWindow::overrideExtraIcons() const
{
    return d->overrideExtraIcons;
}

void MainWindow::setOverrideExtraIcons(const QString &icons)
{
    d->overrideExtraIcons = icons;
    d->hasOverrideExtraIcons = true;
}

void MainWindowP::applyOverrideIcons(const QStringList &icons)
{
    for (const auto &line : icons) {
        auto s = line.left(line.size()).trimmed();
        if (s.startsWith(QStringLiteral("#")) || s.startsWith(QStringLiteral("//")))
            continue;
        auto pair = s.split(QLatin1Char(','));
        if (pair.isEmpty())
            continue;
        if (pair.size() > 3 ) {
            FC_WARN("Invalid icon override in stylesheet: " << s.toUtf8().constData());
            continue;
        }
        QString path;
        QByteArray name = pair[0].trimmed().toUtf8();
        QPixmap icon;
        if (pair.size() >= 2) {
            path = pair[1].trimmed();
            if (path.size()) {
                QSize size(64, 64);
                if (pair.size() == 3) {
                    auto sz = pair[2].trimmed().split(
                            QLatin1Char('x'),
#if QT_VERSION < QT_VERSION_CHECK(5, 14, 0)
                            QString::KeepEmptyParts, 
#else
                            Qt::KeepEmptyParts, 
#endif
                            Qt::CaseInsensitive);
                    if (sz.size() >= 1) {
                        size.setWidth(sz[0].toInt());
                        if (sz.size() > 1)
                            size.setHeight(sz[1].toInt());
                    }
                }
                QFileInfo fi(path);
                if (fi.exists() && fi.suffix().toLower() == QStringLiteral("svg"))
                    icon = BitmapFactory().pixmapFromSvg(path.toUtf8().constData(), size);
                else
                    BitmapFactory().loadPixmap(path, icon);
                if (icon.isNull())
                    FC_WARN("Failed to load icon for " << name.constData()
                            << " from " << path.toUtf8().constData());
            }
        }
        BitmapFactory().addPixmapToCache(name, icon, path.toUtf8().constData(), true);
    }
}

namespace {
QStringList loadIconSet(std::set<QString> &files,
                        QString content,
                        bool asFileName)
{
    QStringList lines;
    if (asFileName) {
        static QString prefix(QStringLiteral("iconset:"));

        QFileInfo finfo;
        if (QFile::exists(content)) {
            finfo.setFile(content);
        }
        else if (QFile::exists(prefix + content)) {
            finfo.setFile(prefix + content);
        }
        else {
            FC_WARN("Cannot file icon set file " << content.toUtf8().constData());
            return lines;
        }
        if (!files.insert(finfo.canonicalFilePath()).second) {
            FC_WARN("Cyclic icon set import " << content.toUtf8().constData());
            return lines;
        }
        QFile file(finfo.filePath());
        if (!file.open(QFile::ReadOnly | QFile::Text))
            return lines;

        QTextStream str(&file);
        content = str.readAll();
    }

    static QString keyword(QStringLiteral("#import "));
    lines = content.split(QRegularExpression(QStringLiteral("[\r\n]")),Qt::SkipEmptyParts);
    for (auto it = lines.begin(); it != lines.end(); ++it) {
        auto line = it->left(it->size()).trimmed();
        if (!line.startsWith(keyword))
            continue;
        auto importFile = line.right(line.size() - keyword.size()).trimmed();
        for (const auto &s : loadIconSet(files, importFile, /*asFileName*/true))
            it = lines.insert(++it, s);
    }
    return lines;
}

QStringList loadIconSet(QString content, bool asFileName)
{
    std::set<QString> files;
    if (!asFileName)
        return loadIconSet(files, content, false);

    // MainWindow/IconSet holds a ';'-separated list so a theme's icon set can
    // layer over the user's own without either having to edit the other's file.
    // Order is what does it: applyOverrideIcons() lets a later line win, which
    // is the same rule "#import" already relies on.
    QStringList lines;
    for (const auto &entry : content.split(QLatin1Char(';'), Qt::SkipEmptyParts)) {
        auto name = entry.trimmed();
        if (!name.isEmpty())
            lines += loadIconSet(files, name, /*asFileName*/true);
    }
    return lines;
}
} // anonymous namespace

namespace
{

/// Takes away the strips Qt leaves over the docks when their separators get wide.
///
/// Where the style's separator is one pixel wide, macOS's, QMainWindow lays an
/// unseen widget of five over each to grab it by, and moves them with the docks.
/// In a style with a wider one it does neither, nor takes them away: after a
/// change to the Dark or Light theme, which choose FreeCAD's own style, they
/// stayed where the separators had been until the next start, and a click there
/// went nowhere, from the top to the bottom of the 3D view (register 984). Only
/// hidden: Qt keeps them, and shows them again where its separator is thin again.
void hideStaleSeparatorStrips(QMainWindow* mw)
{
    if (mw->style()->pixelMetric(QStyle::PM_DockWidgetSeparatorExtent, nullptr, mw) <= 1) {
        return;
    }
    const auto strips = mw->findChildren<QWidget*>(
        QStringLiteral("qt_qmainwindow_extended_splitter"),
        Qt::FindDirectChildrenOnly);
    for (auto strip : strips) {
        strip->hide();
    }
}

}  // namespace

void MainWindow::changeEvent(QEvent *e)
{
    if (e->type() == QEvent::LanguageChange) {
        d->sizeLabel->setText(tr("Dimension"));

        CommandManager& rclMan = Application::Instance->commandManager();
        std::vector<Command*> cmd = rclMan.getAllCommands();
        for (auto & it : cmd)
            it->languageChange();

        // reload current workbench to retranslate all actions and window titles
        Workbench* wb = WorkbenchManager::instance()->active();
        if (wb) wb->retranslate();
    }
    else if (e->type() == QEvent::StyleChange) {
        if (d->hasOverrideExtraIcons) {
            d->hasOverrideExtraIcons = false;
            d->applyOverrideIcons(loadIconSet(d->overrideExtraIcons, /*asFileName*/true));
        } else
            d->overrideExtraIcons.clear();

        if (d->hasOverrideIcons) {
            d->hasOverrideIcons = false;
            d->applyOverrideIcons(loadIconSet(d->overrideIcons, /*asFileName*/false));
        } else
            d->overrideIcons.clear();

        BitmapFactory().onStyleChange();
        Application::Instance->commandManager().refreshIcons();
        OverlayManager::instance()->refreshIcons();
        // The overlay's sheet carries a colour of the theme, a task panel's
        // ground. The keys that sheet is chosen by are written, and the sheet
        // made, before the theme's own colours are in force: a theme applied
        // with docks overlaid left the ground in the colour of the theme
        // being left (docs/HandsOnQueue.md entry 85). They are in force now.
        OverlayManager::instance()->refresh(nullptr, true);
        TipLabel::refreshIcons();
        hideStaleSeparatorStrips(this);
    }
    else if (e->type() == QEvent::ActivationChange) {
        if (isActiveWindow() && !d->_keepActiveView) {
            QMdiSubWindow* mdi = d->mdiArea->currentSubWindow();
            if (mdi) {
                auto view = dynamic_cast<MDIView*>(mdi->widget());
                // The tab's widget may be a container (Gui::ViewArea), and
                // the active view is the one it embeds, as everywhere else
                // (onWindowActivated, setActiveWindow). Recorded as it
                // stood, the container stayed the active view until the
                // focus next moved into a cell, and whatever asked for the
                // active 3D view meanwhile was told there is none: an edit
                // started then had no viewer.
                if (view)
                    view = view->activeSubView();
                if (view && getMainWindow()->activeWindow() != view) {
                    d->activeView = view;
                    Application::Instance->viewActivated(view);
                }
            }
        }
    }
    else {
        CustomTitleBarWindow::changeEvent(e);
    }
}

void MainWindow::clearStatus() {
    d->currentStatusType = 100;
    statusBar()->setStyleSheet(QStringLiteral("#statusBar{}"));
}

void MainWindow::announceActionMessage(const QString &msg)
{
    // The action label is ours, not QStatusBar's, so nothing announced its
    // text: a listener on statusBar().messageChanged -- a macro, a test --
    // heard the console messages and never the action ones ("Selection not
    // allowed by filter", preselection, command hints). Qt signals are
    // public, so the bar's own signal carries these too.
    Base::StateLocker guard(d->announcingAction, true);
    Q_EMIT statusBar()->messageChanged(msg);
}

void MainWindow::statusMessageChanged(const QString &msg) {
    if (d->announcingAction)
        return;
    if (d->currentStatusMessage != msg) {
        // here probably means the status bar message is changed by QMainWindow
        // internals, e.g. for displaying tooltip and stuff. Set reset what
        // we've changed.
        d->statusTimer->stop();
        d->currentStatusMessage.clear();
        clearStatus();
    }
}

void MainWindow::showMessage(const QString& message, int timeout) {
    if(QApplication::instance()->thread() != QThread::currentThread()) {
        QApplication::postEvent(this, new CustomMessageEvent(MainWindow::Tmp,message,timeout));
        return;
    }
    const QString text = message.simplified();
    d->actionLabel->setText(text);
    announceActionMessage(text);
    if(timeout == 0)
        timeout = ViewParams::getStatusMessageTimeout();
    if(timeout > 0) {
        d->actionTimer->setSingleShot(true);
        d->actionTimer->start(timeout);
    }else
        d->actionTimer->stop();
}

QString MainWindow::shownMessage() const
{
    return d->actionLabel->text();
}

void MainWindow::showHints(const std::list<InputHint>& hints)
{
    d->toolHints = hints;
    d->showAllHints();
}

void MainWindow::hideHints()
{
    d->toolHints.clear();
    d->showAllHints();
}

void MainWindow::updateEditHints()
{
    std::list<InputHint> hints = EditEnd::hints();
    if (hints == d->editHints) {
        return;
    }
    d->editHints = std::move(hints);
    d->showAllHints();
}

namespace
{
// Whether a widget owns its own show/hide lifecycle -- the progress bar, which
// the sequencer shows only while an operation runs. Such a widget carries a
// userEnabled property, which the registry drives instead of calling
// setVisible() behind the widget's back.
bool statusItemOwnsVisibility(QWidget* widget)
{
    return widget->property("userEnabled").isValid();
}

void applyStatusItemEnabled(QWidget* widget, bool enabled)
{
    if (statusItemOwnsVisibility(widget)) {
        widget->setProperty("userEnabled", enabled);
    }
    else {
        widget->setVisible(enabled);
    }
}
}  // namespace

void MainWindow::addStatusBarItem(QWidget* widget, const StatusBarItemSpec& spec)
{
    if (!widget) {
        return;
    }

    // One id, one registration: re-registering replaces rather than duplicates.
    removeStatusBarItem(spec.id);

    if (!spec.id.isEmpty()) {
        widget->setObjectName(QString::fromUtf8(spec.id));
    }
    if (!spec.title.isEmpty()) {
        widget->setWindowTitle(spec.title);
    }

    StatusBarItem item;
    item.spec = spec;
    item.widget = widget;
    // Everything starts visible; a persistent item then takes whatever the
    // user last chose.
    item.enabled = true;
    if (spec.persistentVisibility && !spec.id.isEmpty()) {
        item.enabled = d->hStatusBar->GetBool(spec.id.constData(), true);
    }
    d->statusBarItems.push_back(item);

    relayoutStatusBar();
}

void MainWindow::removeStatusBarItem(const QByteArray& id)
{
    auto& items = d->statusBarItems;
    auto it = std::find_if(items.begin(), items.end(), [&](const StatusBarItem& i) {
        return i.spec.id == id;
    });
    if (it == items.end()) {
        return;
    }
    if (it->widget && it->placed) {
        statusBar()->removeWidget(it->widget);
    }
    items.erase(it);
    relayoutStatusBar();
}

void MainWindow::relayoutStatusBar()
{
    QStatusBar* sb = statusBar();

    // addWidget()/addPermanentWidget() force-show what they take, so a relayout
    // in the middle of an operation would reveal a progress bar that is not
    // running. Remember what was actually on screen and put it back.
    QHash<QWidget*, bool> wasVisible;
    for (auto& item : d->statusBarItems) {
        if (item.widget) {
            wasVisible.insert(item.widget, item.widget->isVisible());
            if (item.placed) {
                sb->removeWidget(item.widget);
                item.placed = false;
            }
        }
    }

    // Left slot before right slot; within a slot, ascending order. Stable, so
    // two items claiming one order keep their registration sequence.
    std::stable_sort(d->statusBarItems.begin(),
                     d->statusBarItems.end(),
                     [](const StatusBarItem& a, const StatusBarItem& b) {
                         if (a.spec.slot != b.spec.slot) {
                             return a.spec.slot == StatusBarSlot::Left;
                         }
                         return a.spec.order < b.spec.order;
                     });

    for (auto& item : d->statusBarItems) {
        if (!item.widget) {
            continue;
        }
        if (item.spec.slot == StatusBarSlot::Left) {
            sb->addWidget(item.widget, item.spec.stretch);
        }
        else {
            sb->addPermanentWidget(item.widget, item.spec.stretch);
        }
        item.placed = true;

        if (statusItemOwnsVisibility(item.widget)) {
            item.widget->setProperty("userEnabled", item.enabled);
            item.widget->setVisible(item.enabled && wasVisible.value(item.widget, false));
        }
        else {
            // The registry's intent, not isVisible(): during construction the
            // window is not shown yet and isVisible() is false for everything.
            item.widget->setVisible(item.enabled);
        }
    }
}

void MainWindow::setStatusBarItemEnabled(const QByteArray& id, bool enabled)
{
    auto it = std::find_if(d->statusBarItems.begin(),
                           d->statusBarItems.end(),
                           [&](const StatusBarItem& i) { return i.spec.id == id; });
    if (it == d->statusBarItems.end()) {
        return;
    }
    it->enabled = enabled;
    if (it->widget) {
        applyStatusItemEnabled(it->widget, enabled);
    }
    if (it->spec.persistentVisibility && !id.isEmpty()) {
        d->hStatusBar->SetBool(id.constData(), enabled);
    }
}

void MainWindow::buildStatusBarContextMenu(QMenu& menu)
{
    // relayoutStatusBar() keeps the vector sorted, so the menu reads in the
    // order the bar does.
    for (auto& item : d->statusBarItems) {
        QWidget* widget = item.widget;
        if (!widget) {
            continue;
        }
        // A widget that titles itself (the progress bar, the unit chooser)
        // registers with an empty spec title; fall back to its own.
        const QString title = item.spec.title.isEmpty() ? widget->windowTitle() : item.spec.title;
        if (title.isEmpty()) {
            continue;
        }
        QAction* action = menu.addAction(title);
        action->setCheckable(true);
        action->setChecked(item.enabled);
        const QByteArray id = item.spec.id;
        connect(action, &QAction::toggled, this, [this, id](bool on) {
            setStatusBarItemEnabled(id, on);
        });
    }
}

QWidget* MainWindow::statusBarItem(const QByteArray& id) const
{
    for (const auto& item : d->statusBarItems) {
        if (item.spec.id == id) {
            return item.widget;
        }
    }
    return nullptr;
}

bool MainWindow::isStatusBarItem(const QWidget* widget) const
{
    if (!widget) {
        return false;
    }
    for (const auto& item : d->statusBarItems) {
        if (item.widget == widget) {
            return true;
        }
    }
    return false;
}

void MainWindow::showStatus(int type, const QString& message)
{
    if(QApplication::instance()->thread() != QThread::currentThread()) {
        QApplication::postEvent(this,
                new CustomMessageEvent(type,message));
        return;
    }

    if(d->currentStatusType < type)
        return;

    d->statusTimer->setSingleShot(true);
    // TODO: hardcode?
    int timeout = 5000;
    d->statusTimer->start(timeout);

    QFontMetrics fm(statusBar()->font());
    QString msg = fm.elidedText(message, Qt::ElideMiddle, this->d->actionLabel->width());
    switch(type) {
    case MainWindow::Err:
        statusBar()->setStyleSheet(d->status->err);
        break;
    case MainWindow::Wrn:
        statusBar()->setStyleSheet(d->status->wrn);
        break;
    case MainWindow::Pane:
        statusBar()->setStyleSheet(QStringLiteral("#statusBar{}"));
        break;
    default:
        statusBar()->setStyleSheet(d->status->msg);
        break;
    }
    d->currentStatusType = type;
    d->currentStatusMessage = msg.simplified();
    statusBar()->showMessage(d->currentStatusMessage, timeout);
}


// set text to the pane
void MainWindow::setPaneText(int i, QString text)
{
    if (i==1) {
        showStatus(MainWindow::Pane, text);
    }
    else if (i==2) {
        d->sizeLabel->setText(text);
    }
}


void MainWindow::setUserSchema(int userSchema)
{
    d->sizeLabel->setUserSchema(userSchema);
}


void MainWindow::customEvent(QEvent* e)
{
    if (e->type() == QEvent::User) {
        auto ce = static_cast<Gui::CustomMessageEvent*>(e);
        QString msg = ce->message();
        switch(ce->type()) {
        case MainWindow::Log: {
            if (msg.startsWith(QStringLiteral("#Inventor V2.1 ascii "))) {
                Gui::Document *d = Application::Instance->activeDocument();
                if (d) {
                    auto view = new ViewProviderExtern();
                    try {
                        view->setModeByString("1",msg.toUtf8().constData());
                        d->setAnnotationViewProvider("Vdbg",view);
                    }
                    catch (...) {
                        delete view;
                    }
                }
            }
            break;
        } case MainWindow::Tmp: {
            showMessage(msg, ce->timeout());
            break;
        } default:
            showStatus(ce->type(),msg);
        }
    }
    else if (e->type() == ActionStyleEvent::EventType) {
        auto scheme = static_cast<QSint::FreeCADPanelScheme*>(
            QSint::FreeCADPanelScheme::defaultScheme());
        const bool clear =
            static_cast<ActionStyleEvent*>(e)->getType() == ActionStyleEvent::Clear;
        // the look itself, a task view open or not
        if (clear) {
            scheme->clearActionStyle();
        }
        else {
            scheme->restoreActionStyle();
        }
        QList<TaskView::TaskView*> tasks = findChildren<TaskView::TaskView*>();
        for (auto & task : tasks) {
            if (clear) {
                task->clearActionStyle();
            }
            else {
                task->restoreActionStyle();
            }
        }
        // Every panel in that look takes it again: each dialog has a page of
        // its own, in the task view or hosted in a view, and one open when
        // the theme changed kept the look it was made with -- under Dark, a
        // light box under the theme's light text (register 595)
        for (QWidget* w : QApplication::allWidgets()) {
            auto panel = qobject_cast<QSint::ActionPanel*>(w);
            if (panel && panel->scheme() == scheme) {
                panel->setScheme(scheme);
            }
        }
    }
}

QMdiArea *MainWindow::getMdiArea() const
{
    return d->mdiArea;
}

// ----------------------------------------------------------

namespace {
// The one status bar observer's connection to the report view's settings
// (kept here and not in the class, whose header would need the signal's).
fastsignals::scoped_connection _statusBarColors;
}

StatusBarObserver::StatusBarObserver()
  : WindowParameter("OutputWindow")
{
    // The three colours are the report view's settings, read where their
    // defaults are and followed when they change. A text colour of 0 is
    // "the window's", which the status bar has always shown as black.
    auto apply = [this](const char *name) {
        auto format = QStringLiteral("#statusBar{color: %1}");
        if (!name)
            return;
        if (strcmp(name, "colorText") == 0)
            this->msg = format.arg(App::Color::fromPackedRGB<QColor>(
                        ReportViewParams::getcolorText()).name());
        else if (strcmp(name, "colorWarning") == 0)
            this->wrn = format.arg(App::Color::fromPackedRGB<QColor>(
                        ReportViewParams::getcolorWarning()).name());
        else if (strcmp(name, "colorError") == 0)
            this->err = format.arg(App::Color::fromPackedRGB<QColor>(
                        ReportViewParams::getcolorError()).name());
    };
    for (const char *name : {"colorText", "colorWarning", "colorError"})
        apply(name);
    _statusBarColors = ReportViewParams::signalParamChanged().connect(apply);
    Base::Console().AttachObserver(this);
    getWindowParameter()->Attach(this);
    getWindowParameter()->NotifyAll();
}

StatusBarObserver::~StatusBarObserver()
{
    _statusBarColors.disconnect();
    getWindowParameter()->Detach(this);
    Base::Console().DetachObserver(this);
}

void StatusBarObserver::OnChange(Base::Subject<const char*> &rCaller, const char * sReason)
{
    ParameterGrp& rclGrp = ((ParameterGrp&)rCaller);
    auto format = QStringLiteral("#statusBar{color: %1}");
    if (strcmp(sReason, "colorCritical") == 0) {
        unsigned long col = rclGrp.GetUnsigned( sReason );
        this->critical = format.arg(QColor((col >> 24) & 0xff,(col >> 16) & 0xff,(col >> 8) & 0xff).name());
    }
}

void StatusBarObserver::SendLog(const std::string& notifiername, const std::string& msg, Base::LogStyle level,
                                Base::IntendedRecipient recipient, Base::ContentType content)
{
    (void) notifiername;

    // Do not log untranslated messages, or messages intended only to a developer to status bar
    if( recipient == Base::IntendedRecipient::Developer ||
        content == Base::ContentType::Untranslated ||
        content == Base::ContentType::Untranslatable )
        return;

    int messageType = -1;
    switch(level){
        case Base::LogStyle::Warning:
            messageType = MainWindow::Wrn;
            break;
        case Base::LogStyle::Message:
            messageType = MainWindow::Msg;
            break;
        case Base::LogStyle::Error:
            messageType = MainWindow::Err;
            break;
        case Base::LogStyle::Log:
            messageType = MainWindow::Log;
            break;
        case Base::LogStyle::Critical:
            messageType = MainWindow::Critical;
            break;
        default:
            break;
    }

    // Send the event to the main window to allow thread-safety. Qt will delete it when done.
    auto ev = new CustomMessageEvent(messageType, QString::fromUtf8(msg.c_str()));
    QApplication::postEvent(getMainWindow(), ev);
}

// -------------------------------------------------------------

int ActionStyleEvent::EventType = -1;

ActionStyleEvent::ActionStyleEvent(Style type)
  : QEvent(QEvent::Type(EventType)), type(type)
{
}

ActionStyleEvent::Style ActionStyleEvent::getType() const
{
    return type;
}


#include "moc_MainWindow.cpp"
#include "MainWindow.moc"
