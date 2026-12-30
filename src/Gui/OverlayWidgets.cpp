/****************************************************************************
 *   Copyright (c) 2020 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# include <QAction>
# include <QApplication>
# include <QBoxLayout>
# include <QComboBox>
# include <QDockWidget>
# include <QHeaderView>
# include <QKeyEvent>
# include <QMdiArea>
# include <QMenu>
# include <QPainter>
# include <QPointer>
# include <QSpacerItem>
# include <QSplitter>
# include <QStyleOption>
# include <QTabBar>
# include <QTextStream>
# include <QTimerEvent>
# include <QToolTip>
# include <QTreeView>
# include <QScrollBar>
# include <QCheckBox>
# include <QGroupBox>
# include <QLabel>
# include <QLineEdit>
# include <QRadioButton>
#endif

#include <QPainterPath>
#include <QPropertyAnimation>

#include <array>
#include <unordered_map>

#include "OverlayWidgets.h"

#include <algorithm>

#include <Base/Tools.h>
#include <Base/Console.h>
#include <App/Application.h>
#include "Application.h"
#include "BitmapFactory.h"
#include "Clipping.h"
#include "ComboView.h"
#include "Command.h"
#include "Control.h"
#include "MainWindow.h"
#include "MainWindowParams.h"
#include "MDIView.h"
#include "NaviCube.h"
#include "OverlayManager.h"
#include "OverlayParams.h"
#include "PythonConsole.h"
#include "ReportView.h"
#include "TaskView/TaskView.h"
#include "ThemeParams.h"
#include "Tree.h"
#include "TreeParams.h"
#include "propertyeditor/PropertyEditor.h"

FC_LOG_LEVEL_INIT("Dock", true, true);

using namespace Gui;

OverlayDragFrame *OverlayTabWidget::_DragFrame;
QDockWidget *OverlayTabWidget::_DragFloating;

/// The stand-in that shows where a panel dragged out past the window would
/// float: gone at the end of every drag, not hidden (register 654). It is a
/// dock window of the main window, given the dragged panel's title: kept
/// for the next drag, it was listed in View > Panels under that title, and
/// one that a drag left shown -- endDrag() hid the drag frame twice and it
/// never -- stood as a bare "Transaction log" beside the real one.
void OverlayTabWidget::dropDragFloating()
{
    if (!_DragFloating)
        return;
    QDockWidget *stand = _DragFloating;
    _DragFloating = nullptr;
    stand->hide();
    stand->deleteLater();
}
QWidget *OverlayTabWidget::_Dragging;
bool OverlayTabWidget::_tearingDown = false;
OverlayTabWidget *OverlayTabWidget::_LeftOverlay;
OverlayTabWidget *OverlayTabWidget::_RightOverlay;
OverlayTabWidget *OverlayTabWidget::_TopOverlay;
OverlayTabWidget *OverlayTabWidget::_BottomOverlay;

static inline int widgetMinSize(const QWidget *widget, bool margin=false)
{
    return widget->fontMetrics().ascent()
        + widget->fontMetrics().descent() + (margin?4:0);
}

// -----------------------------------------------------------

OverlayProxyWidget::OverlayProxyWidget(OverlayTabWidget *tabOverlay)
    :QWidget(tabOverlay->parentWidget()), owner(tabOverlay), _hintColor(QColor(50,50,50,150))
{
    dockArea = owner->getDockArea();
    timer.setSingleShot(true);
    QObject::connect(&timer, &QTimer::timeout, this, &OverlayProxyWidget::onTimer);
    setAttribute(Qt::WA_TransparentForMouseEvents, true);
}

bool OverlayProxyWidget::isActivated() const
{
    return drawLine && isVisible();
}

OverlayProxyWidget::HitTest OverlayProxyWidget::hitTest(const QPoint &globalPt, bool delay)
{
    if (!isVisible() || !owner->count())
        return HitTest::HitNone;

    auto pt = mapFromGlobal(globalPt);

    QTabBar *tabbar = owner->tabBar();
    if (tabbar->isVisible() && tabbar->tabAt(pt)>=0) {
        ToolTip::showText(globalPt, QObject::tr("Press ESC to hide hint"), this);
        return HitTest::HitOuter;
    }

    HitTest hit = HitTest::HitNone;
    QRect rect = this->getRect();
    QSize s = this->size();
    int hintSize = OverlayParams::getDockOverlayHintTriggerSize();
    // if (owner->getState() == OverlayTabWidget::State::HintHidden)
    //     hintSize *= 2;
    switch(dockArea) {
    case Qt::LeftDockWidgetArea:
        if (pt.y() >= 0 && pt.y() <= s.height() && pt.x() > 0 && pt.x() < hintSize)
            hit = HitTest::HitOuter;
        break;
    case Qt::RightDockWidgetArea:
        if (pt.y() >= 0 && pt.y() <= s.height() && pt.x() < s.width() && pt.x() > -hintSize)
            hit = HitTest::HitOuter;
        break;
    case Qt::TopDockWidgetArea:
        if (pt.x() >= 0 && pt.x() <= s.width() && pt.y() > 0 && pt.y() < hintSize)
            hit = HitTest::HitOuter;
        break;
    case Qt::BottomDockWidgetArea:
        if (pt.x() >= 0 && pt.x() <= s.width() && pt.y() < s.height() && pt.y() > -hintSize)
            hit = HitTest::HitOuter;
        break;
    }
    if (rect.contains(pt)) {
        hit = HitTest::HitInner;
        ToolTip::showText(globalPt, QObject::tr("Press ESC to hide hint"), this);
    } else if (drawLine)
        ToolTip::hideText();

    if (owner->getState() == OverlayTabWidget::State::HintHidden) {
        if (hit == HitTest::HitNone)
            owner->setState(OverlayTabWidget::State::Normal);
        else {
            hit = HitTest::HitNone;
            ToolTip::hideText();
        }
    }
    if (hit != HitTest::HitNone) {
        if (drawLine)
            timer.stop();
        else if (delay) {
            if (!timer.isActive())
                timer.start(OverlayParams::getDockOverlayHintDelay());
            return hit;
        } else {
            timer.stop();
            owner->setState(OverlayTabWidget::State::Hint);
            drawLine = true;
            update();
        }
        auto activeView = getMainWindow()->activeWindow();
        bool overlayOnHoverAllowed = activeView && activeView->onHasMsg("AllowsOverlayOnHover");

        if(owner->getState() != OverlayTabWidget::State::Hidden
                && hit == HitTest::HitOuter
                && overlayOnHoverAllowed
                && OverlayParams::getDockOverlayActivateOnHover()) {
            if (owner->isVisible() && owner->tabBar()->isVisible()) {
                QSize size = owner->tabBar()->size();
                QPoint pt = owner->tabBar()->mapToGlobal(
                                QPoint(size.width(), size.height()));
                QPoint pos = OverlayManager::pointerPos();
                switch(this->dockArea) {
                case Qt::LeftDockWidgetArea:
                case Qt::RightDockWidgetArea:
                    if (pos.y() < pt.y())
                        return HitTest::HitNone;
                    break;
                case Qt::TopDockWidgetArea:
                case Qt::BottomDockWidgetArea:
                    if (pos.x() < pt.x())
                        return HitTest::HitNone;
                    break;
                default:
                    break;
                }
            }
            owner->setState(OverlayTabWidget::State::Showing);
        }

    } else if (!drawLine) {
        timer.stop();
    } else if (delay) {
        if (!timer.isActive())
            timer.start(OverlayParams::getDockOverlayHintDelay());
    } else {
        timer.stop();
        owner->setState(OverlayTabWidget::State::Normal);
        drawLine = false;
        ToolTip::hideText();
        update();
    }
    return hit;
}

void OverlayProxyWidget::onTimer()
{
    hitTest(OverlayManager::pointerPos(), false);
}

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
void OverlayProxyWidget::enterEvent(QEvent *)
#else
void OverlayProxyWidget::enterEvent(QEnterEvent *)
#endif
{
    if(!owner->count())
        return;

    if (!drawLine) {
        if (!timer.isActive())
            timer.start(OverlayParams::getDockOverlayHintDelay());
    }
}

void OverlayProxyWidget::hideEvent(QHideEvent *)
{
    drawLine = false;
}

void OverlayProxyWidget::onMousePress()
{
    if(!owner->count())
        return;

    if (owner->getState() == OverlayTabWidget::State::HintHidden)
        return;

    owner->setState(OverlayTabWidget::State::Showing);
}

QBrush OverlayProxyWidget::hintColor() const
{
    return _hintColor;
}

void OverlayProxyWidget::setHintColor(const QBrush &brush)
{
    _hintColor = brush;
}

QRect OverlayProxyWidget::getRect() const
{
    QRect rect = this->rect();
    if (owner->isVisible() && owner->tabBar()->isVisible()) {
        QSize size = owner->tabBar()->size();
        QPoint pt = owner->tabBar()->mapToGlobal(
                        QPoint(size.width(), size.height()));
        pt = this->mapFromGlobal(pt);
        switch(this->dockArea) {
            case Qt::LeftDockWidgetArea:
            case Qt::RightDockWidgetArea:
                rect.setTop(pt.y());
                break;
            case Qt::TopDockWidgetArea:
            case Qt::BottomDockWidgetArea:
                rect.setLeft(pt.x());
                break;
            default:
                break;
        }
    }
    switch(this->dockArea) {
        case Qt::LeftDockWidgetArea:
            if (int offset = OverlayParams::getDockOverlayHintLeftOffset())
                rect.moveTop(std::max(rect.top()+offset, rect.bottom()-10));
            if (int length = OverlayParams::getDockOverlayHintLeftLength())
                 rect.setHeight(std::min(length, rect.height()));
            break;
        case Qt::RightDockWidgetArea:
            if (int offset = OverlayParams::getDockOverlayHintRightOffset())
                rect.moveTop(std::max(rect.top()+offset, rect.bottom()-10));
            if (int length = OverlayParams::getDockOverlayHintRightLength())
                 rect.setHeight(std::min(length, rect.height()));
            break;
        case Qt::TopDockWidgetArea:
            if (int offset = OverlayParams::getDockOverlayHintTopOffset())
                rect.moveLeft(std::max(rect.left()+offset, rect.right()-10));
            if (int length = OverlayParams::getDockOverlayHintTopLength())
                 rect.setWidth(std::min(length, rect.width()));
            break;
        case Qt::BottomDockWidgetArea:
            if (int offset = OverlayParams::getDockOverlayHintBottomOffset())
                rect.moveLeft(std::max(rect.left()+offset, rect.right()-10));
            if (int length = OverlayParams::getDockOverlayHintBottomLength())
                 rect.setWidth(std::min(length, rect.width()));
            break;
        default:
            break;
    }
    return rect;
}

void OverlayProxyWidget::paintEvent(QPaintEvent *)
{
    if(!drawLine)
        return;
    QPainter painter(this);
    // in a colour that stands out from the view where it is drawn
    const QColor hint = OverlayManager::overlayHintColour(_hintColor.color(), owner);
    painter.setOpacity(hint.alphaF());
    painter.setPen(Qt::transparent);
    painter.setBrush(hint);

    QRect rect = this->getRect();
    painter.drawRect(rect);
}

OverlayToolButton::OverlayToolButton(QWidget *parent)
    :QToolButton(parent)
{
    setCursor(Qt::ArrowCursor);
}

void OverlayToolButton::setIconColor(const QColor &color)
{
    if (_iconColor == color)
        return;
    _iconColor = color;
    update();
}

QColor OverlayToolButton::effectiveIconColor() const
{
    if (_iconColor.isValid())
        return _iconColor;
    // Not the button's palette: under a style sheet that is not the colour
    // its neighbours' text is drawn in, and it changes with the window
    // being the active one. A dark theme has light glyphs, a light one the
    // files as they are. White and nothing dimmer: the files are black at
    // half opacity, so a glyph ends half way from its ground to this colour.
    return Application::isDarkTheme() ? QColor(0xff, 0xff, 0xff) : QColor();
}

QPixmap OverlayToolButton::tinted(const QPixmap &pixmap, const QColor &color)
{
    if (pixmap.isNull() || !color.isValid())
        return pixmap;
    QImage image = pixmap.toImage().convertToFormat(QImage::Format_ARGB32);
    const int r = color.red(), g = color.green(), b = color.blue();
    for (int y = 0; y < image.height(); ++y) {
        auto line = reinterpret_cast<QRgb*>(image.scanLine(y));
        for (int x = 0; x < image.width(); ++x) {
            const QRgb px = line[x];
            const int alpha = qAlpha(px);
            if (!alpha)
                continue;
            // how light the pixel is, of 255: none of the colour at white
            const int light = qGray(px);
            line[x] = qRgba((r * (255 - light) + qRed(px) * light) / 255,
                            (g * (255 - light) + qGreen(px) * light) / 255,
                            (b * (255 - light) + qBlue(px) * light) / 255,
                            alpha);
        }
    }
    QPixmap out = QPixmap::fromImage(image);
    out.setDevicePixelRatio(pixmap.devicePixelRatio());
    return out;
}

void OverlayToolButton::initStyleOption(QStyleOptionToolButton *option) const
{
    QToolButton::initStyleOption(option);
    if (option->icon.isNull())
        return;
    const QColor color = effectiveIconColor();
    // Black on a button whose text is black: the file as it is
    if (!color.isValid() || (color.rgb() & 0xffffff) == 0)
        return;
    if (_tintedOf != option->icon.cacheKey() || _tintedIn != color.rgba()
            || _tintedAt != option->iconSize) {
        _tinted = QIcon();
        for (auto mode : {QIcon::Normal, QIcon::Disabled}) {
            for (auto state : {QIcon::Off, QIcon::On}) {
                _tinted.addPixmap(
                    tinted(option->icon.pixmap(option->iconSize, devicePixelRatioF(), mode, state),
                           color),
                    mode, state);
            }
        }
        _tintedOf = option->icon.cacheKey();
        _tintedIn = color.rgba();
        _tintedAt = option->iconSize;
    }
    option->icon = _tinted;
}

// --------------------------------------------------------------------

OverlayTabWidget::~OverlayTabWidget()
{
    // Before ~QWidget deletes the docks in this overlay's splitter: a report
    // view or console going sets its scroll bars' range, and the overlay
    // scroll bars placed then asked every overlay for its count -- this one's
    // tab bar already gone (SIGSEGV at exit, register 500). The overlays go
    // only with the main window, so once one goes they all are going.
    _tearingDown = true;
}

OverlayTabWidget::OverlayTabWidget(QWidget *parent, Qt::DockWidgetArea pos)
    :QTabWidget(parent), dockArea(pos)
{
    // This is necessary to capture any focus lost from switching the tab,
    // otherwise the lost focus will leak to the parent, i.e. MdiArea, which may
    // cause unexpected Mdi sub window switching.
    // setFocusPolicy(Qt::StrongFocus);

    _imageScale = 0.0;

    splitter = new OverlaySplitter(this);
    // its resizes decide whether the members' minimums fit (fitMembers)
    splitter->installEventFilter(this);

    _graphicsEffect = new OverlayGraphicsEffect(splitter);
    splitter->setGraphicsEffect(_graphicsEffect);

    _graphicsEffectTab = new OverlayGraphicsEffect(this);
    _graphicsEffectTab->setEnabled(false);
    tabBar()->setGraphicsEffect(_graphicsEffectTab);

    Command *cmdHide = nullptr;
    switch(pos) {
    case Qt::LeftDockWidgetArea:
        _LeftOverlay = this;
        setTabPosition(QTabWidget::West);
        splitter->setOrientation(Qt::Vertical);
        cmdHide = Application::Instance->commandManager().getCommandByName("Std_DockOverlayToggleLeft");
        break;
    case Qt::RightDockWidgetArea:
        _RightOverlay = this;
        setTabPosition(QTabWidget::East);
        splitter->setOrientation(Qt::Vertical);
        cmdHide = Application::Instance->commandManager().getCommandByName("Std_DockOverlayToggleRight");
        break;
    case Qt::TopDockWidgetArea:
        _TopOverlay = this;
        setTabPosition(QTabWidget::North);
        splitter->setOrientation(Qt::Horizontal);
        cmdHide = Application::Instance->commandManager().getCommandByName("Std_DockOverlayToggleTop");
        break;
    case Qt::BottomDockWidgetArea:
        _BottomOverlay = this;
        setTabPosition(QTabWidget::South);
        splitter->setOrientation(Qt::Horizontal);
        cmdHide = Application::Instance->commandManager().getCommandByName("Std_DockOverlayToggleBottom");
        break;
    default:
        break;
    }

    proxyWidget = new OverlayProxyWidget(this);
    proxyWidget->hide();
    _setOverlayMode(proxyWidget,OverlayOption::Enable);

    setOverlayMode(true);
    hide();

    actTransparent.setCheckable(true);
    actTransparent.setData(QStringLiteral("OBTN Transparent"));
    actTransparent.setParent(this);
    addAction(&actTransparent);

    actAutoHide.setData(QStringLiteral("OBTN AutoHide"));

    actEditHide.setData(QStringLiteral("OBTN EditHide"));

    actEditShow.setData(QStringLiteral("OBTN EditShow"));

    actTaskShow.setData(QStringLiteral("OBTN TaskShow"));

    actNoAutoMode.setData(QStringLiteral("OBTN NoAutoMode"));

    actAutoMode.setData(QStringLiteral("OBTN AutoMode"));
    actAutoMode.setParent(this);
    autoModeMenu.hide();
    autoModeMenu.setToolTipsVisible(true);
    autoModeMenu.addAction(&actNoAutoMode);
    autoModeMenu.addAction(&actAutoHide);
    autoModeMenu.addAction(&actEditShow);
    autoModeMenu.addAction(&actEditHide);
    autoModeMenu.addAction(&actTaskShow);
    addAction(&actAutoMode);

    actOverlay.setData(QStringLiteral("OBTN Overlay"));
    actOverlay.setParent(this);
    addAction(&actOverlay);

    if (cmdHide)
        cmdHide->addTo(this);

    retranslate();
    refreshIcons();

    connect(tabBar(), &QTabBar::tabBarClicked, this, &OverlayTabWidget::onCurrentChanged);
    connect(tabBar(), &QTabBar::tabMoved, this, &OverlayTabWidget::onTabMoved);
    tabBar()->installEventFilter(this);

    timer.setSingleShot(true);
    connect(&timer, &QTimer::timeout, this, &OverlayTabWidget::setupLayout);

    repaintTimer.setSingleShot(true);
    connect(&repaintTimer, &QTimer::timeout, this, &OverlayTabWidget::onRepaint);

    _animator = new QPropertyAnimation(this, "animation", this);
    _animator->setStartValue(0.0);
    _animator->setEndValue(1.0);
    connect(_animator, &QAbstractAnimation::stateChanged,
            this, &OverlayTabWidget::onAnimationStateChanged);
}

void OverlayTabWidget::refreshIcons()
{
    actOverlay.setIcon(BitmapFactory().pixmap("qss:overlay/overlay.svg"));
    actNoAutoMode.setIcon(BitmapFactory().pixmap("qss:overlay/mode.svg"));
    actTaskShow.setIcon(BitmapFactory().pixmap("qss:overlay/taskshow.svg"));
    actEditShow.setIcon(BitmapFactory().pixmap("qss:overlay/editshow.svg"));
    actEditHide.setIcon(BitmapFactory().pixmap("qss:overlay/edithide.svg"));
    actTransparent.setIcon(BitmapFactory().pixmap("qss:overlay/transparent.svg"));
    QPixmap pxAutoHide = BitmapFactory().pixmap("qss:overlay/autohide.svg");
    switch(dockArea) {
    case Qt::LeftDockWidgetArea:
        actAutoHide.setIcon(pxAutoHide);
        break;
    case Qt::RightDockWidgetArea:
        actAutoHide.setIcon(pxAutoHide.transformed(QTransform().scale(-1,1)));
        break;
    case Qt::TopDockWidgetArea:
        actAutoHide.setIcon(pxAutoHide.transformed(QTransform().rotate(90)));
        break;
    case Qt::BottomDockWidgetArea:
        actAutoHide.setIcon(pxAutoHide.transformed(QTransform().rotate(-90)));
        break;
    default:
        break;
    }
    syncAutoMode();
}

void OverlayTabWidget::onAnimationStateChanged()
{
    if (_animator->state() != QAbstractAnimation::Running) {
        setAnimation(0);
        if (_animator->startValue().toReal() == 0.0) {
            hide();
            OverlayManager::instance()->refresh();
        }
        if (_state == State::Showing)
            setState(State::Normal);
    }
}

void OverlayTabWidget::setAnimation(qreal t)
{
    if (t != _animation) {
        _animation = t;
        setupLayout();
    }
}

void OverlayTabWidget::startShow()
{
    if (isVisible() || _state > State::Normal)
        return;
    int duration = OverlayParams::getDockOverlayAnimationDuration();
    bool setmode = _state != State::Showing;
    if (duration) {
        _animator->setStartValue(1.0);
        _animator->setEndValue(0.0);
        _animator->setDuration(duration);
        _animator->setEasingCurve((QEasingCurve::Type)OverlayParams::getDockOverlayAnimationCurve());
        _animator->start();
    }
    else if (_state == State::Showing)
        setState(State::Normal);
    proxyWidget->hide();
    show();
    raise();
    if (setmode)
        setOverlayMode(overlaid);
}

QWidget *OverlayTabWidget::createTitleButton(QAction *action, int size)
{
    auto button = new OverlayToolButton(nullptr);
    button->setObjectName(action->data().toString());
    button->setDefaultAction(action);
    button->setAutoRaise(true);
    button->setContentsMargins(0,0,0,0);
    button->setFixedSize(size,size);
    // A button made by hand does not follow its action's visibility, as one
    // in a tool bar does: the "show this panel in its view" button is there
    // only while the Tasks tab shows a panel that has a view.
    if (!action->isVisible())
        button->hide();
    // A context of its own, gone with the button, and not the button itself:
    // GUIApplication drops every connection from an action's changed() to a
    // tool button showing it before Qt makes its own one again
    // (keepOneDefaultActionConnection in GuiApplication.cpp), and with the
    // button as the context this one went too.
    auto follower = new QObject(button);
    QObject::connect(action, &QAction::changed, follower, [button, action]() {
        if (button->isHidden() == action->isVisible())
            button->setVisible(action->isVisible());
    });
    return button;
}

void OverlayTabWidget::startHide()
{
    if (!isVisible()
            || _state > State::Normal
            || (_animator->state() == QAbstractAnimation::Running
                && _animator->startValue().toReal() == 0.0))
    {
        return;
    }
    int duration = OverlayParams::getDockOverlayAnimationDuration();
    if (!duration)
        hide();
    else {
        _animator->setStartValue(0.0);
        _animator->setEndValue(1.0);
        _animator->setDuration(duration);
        _animator->setEasingCurve((QEasingCurve::Type)OverlayParams::getDockOverlayAnimationCurve());
        _animator->start();
    }
}

bool OverlayTabWidget::event(QEvent *ev)
{
    switch(ev->type()) {
    case QEvent::MouseButtonRelease:
        if(mouseGrabber() == this) {
            releaseMouse();
            ev->accept();
            return true;
        }
        break;
    case QEvent::MouseMove:
    case QEvent::ContextMenu:
        if(QApplication::mouseButtons() == Qt::NoButton && mouseGrabber() == this) {
            releaseMouse();
            ev->accept();
            return true;
        }
        break;
    case QEvent::MouseButtonPress:
        ev->accept();
        return true;
    default:
        break;
    }
    return QTabWidget::event(ev);
}

int OverlayTabWidget::testAlpha(const QPoint &_pos, int radiusScale)
{
    // Whatever state the panel is in -- its transparent mode on or off, the
    // pointer in it or not -- what it has painted is what is asked for: the
    // answer was "outside" for a panel with the mode off and the pointer in
    // it, whatever it showed there (docs/HandsOnQueue.md entry 86).
    if (!count() || !isVisible())
        return -1;

    if (tabBar()->isVisible() && tabBar()->tabAt(tabBar()->mapFromGlobal(_pos))>=0)
        return -1;

    if (titleBar->isVisible() && titleBar->rect().contains(titleBar->mapFromGlobal(_pos)))
        return -1;

    if (!splitter->isVisible())
        return 0;

    auto pos = splitter->mapFromGlobal(_pos);
    QSize size = splitter->size();
    if (pos.x() < 0 || pos.y() < 0
            || pos.x() >= size.width()
            || pos.y() >= size.height())
    {
        if (this->rect().contains(this->mapFromGlobal(_pos)))
            return 0;
        return -1;
    }

    if (_image.isNull()) {
        auto pixmap = splitter->grab();
        _imageScale = pixmap.devicePixelRatio();
        _image = pixmap.toImage();
    }

    int res = qAlpha(_image.pixel(pos*_imageScale));
    int radius = OverlayParams::getDockOverlayAlphaRadius() * radiusScale;
    if (res || radius<=0 )
        return res;

    radius *= _imageScale;
    for (int i=-radius; i<radius; ++i) {
        for (int j=-radius; j<radius; ++j) {
            if (pos.x()+i < 0 || pos.y()+j < 0
                    || pos.x()+i >= size.width()
                    || pos.y()+j >= size.height())
                continue;
            res = qAlpha(_image.pixel(pos*_imageScale + QPoint(i,j)));
            if (res)
                return res;
        }
    }
    return 0;
}

void OverlayTabWidget::paintEvent(QPaintEvent *ev)
{
    ++repainting;
    if (!_image.isNull())
        _image = QImage();
    QTabWidget::paintEvent(ev);
    --repainting;
}

void OverlayTabWidget::onRepaint()
{
    if (repainting > 0) {
        --repainting;
        return;
    }
    FC_TRACE("repainting");
    ++repainting;
    if (!_image.isNull())
        _image = QImage();
    splitter->repaint();

    // Delay --repainting to avoid infinite repaint trigger
    repaintTimer.start(1);
}

void OverlayTabWidget::scheduleRepaint()
{
    if(!repainting
            && isVisible() 
            && _graphicsEffect)
    {
        repaintTimer.start(100);
    }
}

QColor OverlayTabWidget::effectColor() const
{
    return _graphicsEffect->color();
}

void OverlayTabWidget::setEffectColor(const QColor &color)
{
    _graphicsEffect->setColor(color);
    _graphicsEffectTab->setColor(color);
}

int OverlayTabWidget::effectWidth() const
{
    return _graphicsEffect->size().width();
}

void OverlayTabWidget::setEffectWidth(int s)
{
    auto size = _graphicsEffect->size();
    size.setWidth(s);
    _graphicsEffect->setSize(size);
    _graphicsEffectTab->setSize(size);
}

int OverlayTabWidget::effectHeight() const
{
    return _graphicsEffect->size().height();
}

void OverlayTabWidget::setEffectHeight(int s)
{
    auto size = _graphicsEffect->size();
    size.setHeight(s);
    _graphicsEffect->setSize(size);
    _graphicsEffectTab->setSize(size);
}

qreal OverlayTabWidget::effectOffsetX() const
{
    return _graphicsEffect->offset().x();
}

void OverlayTabWidget::setEffectOffsetX(qreal d)
{
    auto offset = _graphicsEffect->offset();
    offset.setX(d);
    _graphicsEffect->setOffset(offset);
    _graphicsEffectTab->setOffset(offset);
}

qreal OverlayTabWidget::effectOffsetY() const
{
    return _graphicsEffect->offset().y();
}

void OverlayTabWidget::setEffectOffsetY(qreal d)
{
    auto offset = _graphicsEffect->offset();
    offset.setY(d);
    _graphicsEffect->setOffset(offset);
    _graphicsEffectTab->setOffset(offset);
}

qreal OverlayTabWidget::effectBlurRadius() const
{
    return _graphicsEffect->blurRadius();
}

void OverlayTabWidget::setEffectBlurRadius(qreal r)
{
    _graphicsEffect->setBlurRadius(r);
    _graphicsEffectTab->setBlurRadius(r);
}

bool OverlayTabWidget::effectEnabled() const
{
    return _effectEnabled;
}

void OverlayTabWidget::setEffectEnabled(bool enable)
{
    _effectEnabled = enable;
}

bool OverlayTabWidget::outlinesText() const
{
    // 0 as the style sheet says, 1 always, 2 never
    const long wanted = OverlayParams::getDockOverlayTextOutline();
    return wanted == 1 || (wanted != 2 && _effectEnabled);
}

bool OverlayTabWidget::eventFilter(QObject *o, QEvent *ev)
{
    if(ev->type() == QEvent::Resize && o == tabBar()) {
        if (_state <= State::Normal)
            timer.start(10);
    }
    // Every change of the splitter's sizes -- a drag, a dock's toggle
    // action, a tab switch, a restored layout -- moves or resizes its docks
    if (ev->type() == QEvent::Move || ev->type() == QEvent::Resize) {
        if (auto dock = qobject_cast<QDockWidget*>(o)) {
            foldContent(dock);
            // a fold or an unfold by the splitter (a drag, setSizes) changes
            // which members ask for room, and the splitter keeps its size:
            // unfolded past the room, a member kept its minimum and lay over
            // its neighbour (g1pro's Windows runs that started yielded)
            queueFit();
        }
    }
    if ((ev->type() == QEvent::Show || ev->type() == QEvent::Hide)
            && qobject_cast<QDockWidget*>(o))
        queueFit();
    if (ev->type() == QEvent::Resize && o == splitter)
        fitMembers();
    // a member's content whose minimum changed: the fit is decided again
    if (ev->type() == QEvent::LayoutRequest && qobject_cast<QDockWidget*>(o))
        fitMembers();
    return QTabWidget::eventFilter(o, ev);
}

/// A member folded to nothing in the splitter (its slot 0) is put wholly
/// out of the splitter's sight. QSplitter "collapses" a member by moving it
/// up and left by the size it computed for the slot, without hiding it
/// (QSplitterPrivate::setGeo), and setGeometry() then grows it to its minimum
/// size: a dock whose minimum is larger than the overlay -- the Transaction
/// log's 579 x 321 in a 208 high bottom overlay -- was left partly inside the
/// splitter, and the overlay's effect painted it there, over its neighbours'
/// panels and the next overlay's (2026-12-05). It is moved out by its real
/// size, as QSplitter means to. Not hidden: the overlay goes by its members'
/// visibility when it unfolds one (hidden, an unfold left every slot at 0).
void OverlayTabWidget::foldContent(QDockWidget *dock)
{
    int index = dockWidgetIndex(dock);
    if (index < 0)
        return;
    const auto sizes = splitter->sizes();
    if (index >= sizes.size() || sizes[index] != 0)
        return;
    if (dock->geometry().intersects(splitter->rect()))
        dock->move(-dock->width() - 1, -dock->height() - 1);
}

OverlayTabWidget::Yielded *OverlayTabWidget::yielded(QDockWidget *dock)
{
    // the entries of docks gone go first: their address may be a new one's
    _yielded.erase(std::remove_if(_yielded.begin(), _yielded.end(),
                                  [](const auto &entry) { return entry.first.isNull(); }),
                   _yielded.end());
    for (auto &entry : _yielded) {
        if (entry.first == dock)
            return &entry.second;
    }
    return nullptr;
}

/// What a member's content needs along each axis, read now: its layout's
/// minimum, which is what QDockWidgetLayout imposes on it and what it is
/// computed from whether or not the dock yields -- so a yield does not move
/// it, and a content whose minimum changes (its rows, its fonts) is followed
/// rather than pinned at the value read at the yield
QSize OverlayTabWidget::memberMinimum(QDockWidget *dock)
{
    QLayout *layout = dock->layout();
    if (!layout)
        return dock->minimumSizeHint();
    // What Qt will impose on the dock is what counts. But a dock that yielded
    // keeps its layout's minimum from before its content shrank: the
    // Transaction log's 744 stayed after its content went back to 579, in an
    // overlay only (docked, it follows; measured 2026-12-06). So when the
    // layout asks for more than its content needs, it is made to compute again
    // first.
    QSize minimum = layout->minimumSize();
    if (QWidget *content = dock->widget()) {
        const QSize own = content->minimumSize();
        const QSize hint = content->minimumSizeHint();
        const int width = own.width() > 0 ? own.width() : hint.width();
        const int height = own.height() > 0 ? own.height() : hint.height();
        if (minimum.width() > width + 4 || minimum.height() > height + 4) {
            recomputeMinimum(dock);
            minimum = layout->minimumSize();
        }
    }
    return minimum;
}

/// The constraint cycle that makes a dock's layout compute its minimum again
/// (only it did, of a constraint cycle, setWidget() and a hide and show of
/// the content), the dock left yielded or not as it was
void OverlayTabWidget::recomputeMinimum(QDockWidget *dock)
{
    QLayout *layout = dock->layout();
    if (!layout)
        return;
    const QLayout::SizeConstraint constraint = layout->sizeConstraint();
    const bool yields = yielded(dock) != nullptr;
    layout->setSizeConstraint(QLayout::SetNoConstraint);
    dock->setMinimumSize(0, 0);
    layout->invalidate();
    layout->activate();
    layout->setSizeConstraint(constraint);
    if (yields)
        dock->setMinimumSize(1, 1);
    layout->activate();
}

void OverlayTabWidget::yieldMinimum(QDockWidget *dock)
{
    if (yielded(dock))
        return;
    QLayout *layout = dock->layout();
    const Yielded saved {layout ? layout->sizeConstraint() : QLayout::SetDefaultConstraint};
    _yielded.emplace_back(QPointer<QDockWidget>(dock), saved);
    if (layout)
        layout->setSizeConstraint(QLayout::SetNoConstraint);
    dock->setMinimumSize(1, 1);
}

void OverlayTabWidget::restoreMinimum(QDockWidget *dock)
{
    Yielded *entry = yielded(dock);
    if (!entry)
        return;
    const Yielded saved = *entry;
    _yielded.erase(std::remove_if(_yielded.begin(), _yielded.end(),
                                  [dock](const auto &e) { return e.first == dock; }),
                   _yielded.end());
    // No number written back: the layout computes the minimum it imposes
    // again (a saved one is how a transient got pinned)
    if (QLayout *layout = dock->layout()) {
        layout->setSizeConstraint(saved.constraint);
        dock->setMinimumSize(0, 0);
        layout->invalidate();
        layout->activate();
    }
    else {
        dock->setMinimumSize(0, 0);
    }
}

void OverlayTabWidget::queueFit()
{
    if (_fitQueued)
        return;
    _fitQueued = true;
    QPointer<OverlayTabWidget> self(this);
    QTimer::singleShot(0, this, [self]() {
        if (!self)
            return;
        self->_fitQueued = false;
        self->fitMembers();
    });
}

/// Whether \a dock shows a dialog's task panel: a task view in it, not
/// hidden in it (the Combo View's Model tab shown hides it), with a
/// dialog's page shown -- the one member that asks the overlay for room
/// across (fitMembers())
static bool showsDialog(QDockWidget *dock)
{
    const auto views = dock->findChildren<TaskView::TaskView*>();
    for (const TaskView::TaskView *view : views) {
        if (view->currentTaskInfo() && view->isVisibleTo(dock))
            return true;
    }
    return false;
}

void OverlayTabWidget::fitMembers()
{
    if (_fitting)
        return;
    Base::StateLocker guard(_fitting);
    const bool across = splitter->orientation() == Qt::Horizontal;
    const int room = across ? splitter->width() : splitter->height();
    if (room <= 0)
        return;
    const auto sizes = splitter->sizes();
    std::vector<QDockWidget*> members;
    int need = 0;
    for (int i = 0; i < splitter->count(); ++i) {
        auto dock = qobject_cast<QDockWidget*>(splitter->widget(i));
        if (!dock || dock->isHidden())
            continue;
        members.push_back(dock);
        if (i < sizes.size() && sizes[i] == 0)
            continue;   // folded: it asks for no room
        const QSize minimum = memberMinimum(dock);
        need += across ? minimum.width() : minimum.height();
    }
    // The handles as they are laid out: the overlay's own are wider than
    // handleWidth() says (18 px where it says 4, under Xvfb)
    for (int i = 1; i < splitter->count(); ++i) {
        QSplitterHandle *handle = splitter->handle(i);
        if (handle && handle->isVisible())
            need += across ? handle->width() : handle->height();
    }
    const bool fits = need <= room;
    for (auto dock : members) {
        if (fits)
            restoreMinimum(dock);
        else
            yieldMinimum(dock);
    }

    // Across the splitter, the overlay is as wide (or tall) as the widest
    // dialog's task panel shown in it needs, while it needs more than the
    // user's size (registers 480, 484): a task panel at 150 cut its OK and
    // Cancel. Read as the member's minimum plus what the overlay has around
    // its splitter. Only a dialog's panel asks, as docked (TaskView::
    // contentWidth()): every member asking made the bottom overlay as tall
    // as its Transaction log's least height (112 -> 295 px), the left one,
    // the tree's, shorter by as much and as wide as the tree's least
    // width, no dialog open (501; three overlay rows red).
    int acrossNeed = 0;
    for (int i = 0; i < splitter->count(); ++i) {
        auto dock = qobject_cast<QDockWidget*>(splitter->widget(i));
        if (!dock || dock->isHidden() || (i < sizes.size() && sizes[i] == 0))
            continue;
        if (!showsDialog(dock))
            continue;
        const QSize minimum = memberMinimum(dock);
        acrossNeed = std::max(acrossNeed, across ? minimum.height() : minimum.width());
        // At the left or the right, of a width nobody has chosen, here or
        // while docked: as wide as the panel's texts take whole
        if (across || _acrossDragged)
            continue;
        for (const TaskView::TaskView *view : dock->findChildren<TaskView::TaskView*>()) {
            const int whole = view->isVisibleTo(dock) && !view->dockWidthChosen()
                ? view->wholeTextWidth() : 0;
            if (whole > 0)
                acrossNeed = std::max(acrossNeed,
                                      minimum.width() + whole - view->minimumSizeHint().width());
        }
    }
    // What the layout leaves around the splitter, and not what is there now:
    // in a drag the panel has its new width at once and the splitter only at
    // the layout, 10 ms later, and what was read between the two was too
    // little. The panel went below its limit and sprang back (register 1239)
    if (acrossNeed > 0)
        acrossNeed += tabRoom();
    if (acrossNeed != _acrossNeed) {
        _acrossNeed = acrossNeed;
        OverlayManager::instance()->refresh();
    }
}

void OverlayTabWidget::restore(ParameterGrp::handle handle)
{
    if (!handle) {
        hGrp = handle;
        return;
    }
    if (!parentWidget())
        return;
    std::string widgets = handle->GetASCII("Widgets","");
    // At the first restore -- the program starting -- most docks named are
    // still to be made: they come one by one after it, and each saved the
    // panel as it stood, so the stored split was written over before the
    // restore at the end of the start read it back (register 484: restore
    // 700,300,0, then save 0, 0,0, 0,594,0, 0,0,612, then restore 0,0,612).
    // No save while a dock named then is still to come; a later restore (a
    // reload) waits for none, so a dock that is never made holds nothing up.
    const bool first = !_restored;
    _restored = true;
    _pendingDocks.clear();
    // A reload -- a theme's overlay layout or the Overlay preset written here
    // -- says where a panel goes, never that it opens (register 755): a dock
    // the user has closed, hidden and in no overlay, is only registered here,
    // so that opening it puts it in this panel (OverlayManager's reopen), and
    // is taken out of the panel's members, so that it stays closed at the
    // next start too. The first restore, at the start, takes every dock
    // named: a profile saved before 733 has the docks then in an overlay
    // saved closed.
    QStringList skipped;
    for(auto &name : QString::fromUtf8(widgets.c_str()).split(QLatin1Char(','))) {
        if(name.isEmpty())
            continue;
        OverlayManager::instance()->registerDockWidget(name, this);
        auto dock = getMainWindow()->findChild<QDockWidget*>(name);
        if (dock && !first && dock->isHidden()
                && !OverlayManager::instance()->holdsDock(dock)) {
            skipped.append(name);
            continue;
        }
        if(dock)
            addWidget(dock, dock->windowTitle());
        else if (first)
            _pendingDocks.insert(name);
    }
    if (!skipped.isEmpty()) {
        // the members without the closed ones, each keeping its stored size
        const QStringList names = QString::fromUtf8(widgets.c_str()).split(QLatin1Char(','));
        const QStringList sizeList =
            QString::fromUtf8(handle->GetASCII("Sizes", "").c_str()).split(QLatin1Char(','));
        QStringList keptNames, keptSizes;
        for (int i = 0, n = 0; i < names.size(); ++i) {
            if (names[i].isEmpty())
                continue;
            const QString size = n < sizeList.size() ? sizeList[n] : QStringLiteral("0");
            ++n;
            if (skipped.contains(names[i]))
                continue;
            keptNames.append(names[i] + QLatin1Char(','));
            keptSizes.append(size);
        }
        widgets = keptNames.join(QString()).toUtf8().constData();
        Base::StateLocker lock(_saving);
        handle->SetASCII("Widgets", widgets.c_str());
        handle->SetASCII("Sizes", keptSizes.join(QLatin1Char(',')).toUtf8().constData());
    }
    int width = handle->GetInt("Width", 0);
    int height = handle->GetInt("Height", 0);
    int offset1 = handle->GetInt("Offset1", 0);
    int offset2 = handle->GetInt("Offset3", 0);
    setOffset(QSize(offset1,offset2));
    setSizeDelta(handle->GetInt("Offset2", 0));
    _acrossDragged = handle->GetBool("SizeDragged", false);
    if(width && height) {
        QRect rect(0, 0, width, height);
        switch(dockArea) {
        case Qt::RightDockWidgetArea:
            rect.moveRight(parentWidget()->size().width());
            break;
        case Qt::BottomDockWidgetArea:
            rect.moveBottom(parentWidget()->size().height());
            break;
        default:
            break;
        }
        setRect(rect);
    }
    if (handle->GetBool("AutoHide", false))
        setAutoMode(AutoMode::AutoHide);
    else if (handle->GetBool("EditHide", false))
        setAutoMode(AutoMode::EditHide);
    else if (handle->GetBool("EditShow", false))
        setAutoMode(AutoMode::EditShow);
    else if (handle->GetBool("TaskShow", false))
        setAutoMode(AutoMode::TaskShow);
    else {
        setAutoMode(AutoMode::NoAutoMode);
        if (handle->GetBool("Closed", false)) {
            setState(State::Hidden);
        } else if (!isVisible() && !checkAutoHide())
            setState(State::Showing);
    }

    setTransparent(handle->GetBool("Transparent", false));

    _sizemap.clear();
    // Sizes are the docks' named in Widgets, in that order: a dock named
    // there that did not exist yet joined the splitter later, at its end, so
    // the splitter's order is not Widgets' and a size by index went to
    // another dock (register 484). Kept by name, for a dock that comes later.
    std::string savedSizes = handle->GetASCII("Sizes","");
    const QStringList names = QString::fromUtf8(widgets.c_str()).split(QLatin1Char(','));
    const QStringList sizeList = QString::fromUtf8(savedSizes.c_str()).split(QLatin1Char(','));
    _storedSizes.clear();
    bool sized = false;
    for (int i = 0, n = 0; i < names.size(); ++i) {
        if (names[i].isEmpty())
            continue;
        const int size = n < sizeList.size() ? sizeList[n].toInt() : 0;
        ++n;
        _storedSizes[names[i]] = size;
        sized = sized || size > 0;
    }
    if (!sized)
        _storedSizes.clear();
    QList<int> sizes = storedSizes();

    FC_LOG("restore " << objectName().toUtf8().constData() << " " << savedSizes);

    // Sizes that name no size -- all 0, or none stored -- are the panel's
    // tabs: one dock shown, the current tab's (register 484). Set as they
    // were, the splitter shared the panel among all its docks once it had
    // room. A split that names a size is the user's own (the Overlay preset's
    // 652,652,0) and is set as it is.
    bool healed = false;
    _tabsPending = false;
    _sizesPending = false;
    if (sized) {
        getSplitter()->setSizes(sizes);
        for (int i = 0; i < sizes.size(); ++i)
            _sizemap[dockWidget(i)] = sizes[i];
        // not shown: given again, by name, once it is (register 484)
        _sizesPending = !laidOut();
    }
    else if (count() > 0) {
        healed = layOutAsTabs(currentIndex());
        _tabsPending = !healed;
    }
    hGrp = handle;
    // what was stored is put right at once, not at the next tab picked
    if (healed)
        saveTabs();
}

void OverlayTabWidget::saveTabs()
{
    if(!hGrp || !_pendingDocks.empty())
        return;

    std::ostringstream os, os2;
    _sizemap.clear();
    auto sizes = splitter->sizes();
    // A splitter with no room laid out -- the panel not yet shown, or
    // hidden -- has every size 0, which is no layout of the user's: stored,
    // it showed every dock at once at the next start (register 484). The
    // Sizes stored stay as they are then.
    int room = 0;
    for (int s : sizes)
        room += std::max(s, 0);
    // Not shown, or the stored sizes not given yet: the splitter's sizes are
    // its own, not the user's -- a panel not shown still has a size, and its
    // docks, arriving one by one and hidden, got what the splitter gave them
    // ("0,0,612" saved over the preset's "652,652,0" before the main window
    // was shown). Kept as stored, as with no room (register 484)
    if (!laidOut() || _sizesPending)
        room = 0;
    bool first = true;
    for(int i=0,c=splitter->count(); i<c; ++i) {
        auto dock = dockWidget(i);
        if (!dock)
            continue;
        if(dock->objectName().size()) {
            os << dock->objectName().toUtf8().constData() << ",";
            if (first)
                first = false;
            else
                os2 << ",";
            os2 << sizes[i];
        }
        _sizemap[dock] = sizes[i];
    }
    // Widgets and Sizes are written together, always: Sizes are the docks'
    // of Widgets, in that order. With no room laid out, the sizes are the ones
    // stored, by name, in the new order -- the Widgets written alone, in the
    // order the docks came in at the start, paired the old sizes with other
    // docks (register 484)
    // No room and nothing stored: nothing to say yet. Written as zeros, the
    // next start showed every dock at once (g1pro: "0,0,0,0" after
    // Std_DockOverlayAll on a fresh home)
    if (room <= 0 && !sizes.isEmpty() && _storedSizes.empty())
        return;
    if (room <= 0 && !sizes.isEmpty()) {
        const QList<int> kept = storedSizes();
        std::ostringstream os3;
        bool firstKept = true;
        for (int i = 0, c = splitter->count(); i < c; ++i) {
            auto dock = dockWidget(i);
            if (!dock || dock->objectName().isEmpty())
                continue;
            os3 << (firstKept ? "" : ",") << (i < kept.size() ? kept[i] : 0);
            firstKept = false;
        }
        os2.str(os3.str());
    }
    Base::StateLocker lock(_saving);
    hGrp->SetASCII("Widgets", os.str().c_str());
    hGrp->SetASCII("Sizes", os2.str().c_str());
    if (room > 0) {
        _storedSizes.clear();
        for (int i = 0, c = splitter->count(); i < c; ++i) {
            auto dock = dockWidget(i);
            if (dock && !dock->objectName().isEmpty() && i < sizes.size())
                _storedSizes[dock->objectName()] = sizes[i];
        }
    }
    FC_LOG("save " << objectName().toUtf8().constData() << " " << os2.str()
                   << (room > 0 || sizes.isEmpty() ? "" : " (no room: the stored sizes)"));
}

void OverlayTabWidget::onTabMoved(int from, int to)
{
    QWidget *w = splitter->widget(from);
    splitter->insertWidget(to,w);
    saveTabs();
}

void OverlayTabWidget::setTitleBar(QWidget *w)
{
    titleBar = w;
}

void OverlayTabWidget::changeEvent(QEvent *e)
{
    QTabWidget::changeEvent(e);
    if (e->type() == QEvent::LanguageChange)
        retranslate();
}

void OverlayTabWidget::retranslate()
{
    actTransparent.setToolTip(tr("Toggle transparent mode"));
    actNoAutoMode.setText(tr("None"));
    actNoAutoMode.setToolTip(tr("Turn off auto hide/show"));
    actAutoHide.setText(tr("Auto hide"));
    actAutoHide.setToolTip(tr("Auto hide docked widgets on leave"));
    actEditHide.setText(tr("Hide on edit"));
    actEditHide.setToolTip(tr("Auto hide docked widgets on editing"));
    actEditShow.setText(tr("Show on edit"));
    actEditShow.setToolTip(tr("Auto show docked widgets on editing"));
    actTaskShow.setText(tr("Auto task"));
    actTaskShow.setToolTip(tr("Auto show task view for any current task, and hide the view when there is no task."));
    actOverlay.setToolTip(tr("Toggle overlay"));
    syncAutoMode();
}

void OverlayTabWidget::syncAutoMode()
{
    QAction *action = nullptr;
    switch(autoMode) {
    case AutoMode::AutoHide:
        action = &actAutoHide;
        break;
    case AutoMode::EditShow:
        action = &actEditShow;
        break;
    case AutoMode::TaskShow:
        action = &actTaskShow;
        break;
    case AutoMode::EditHide:
        action = &actEditHide;
        break;
    default:
        action = &actNoAutoMode;
        break;
    }
    actAutoMode.setIcon(action->icon());
    if (action == &actNoAutoMode)
        actAutoMode.setToolTip(tr("Select auto show/hide mode"));
    else
        actAutoMode.setToolTip(action->toolTip());
}

void OverlayTabWidget::onAction(QAction *action)
{
    if (action == &actAutoMode) {
        action = autoModeMenu.exec(QCursor::pos());
        if (action == &actNoAutoMode)
            setAutoMode(AutoMode::NoAutoMode);
        else if (action == &actAutoHide)
            setAutoMode(AutoMode::AutoHide);
        else if (action == &actEditShow)
            setAutoMode(AutoMode::EditShow);
        else if (action == &actTaskShow)
            setAutoMode(AutoMode::TaskShow);
        else if (action == &actEditHide)
            setAutoMode(AutoMode::EditHide);
        return;
    }
    else if(action == &actOverlay) {
        OverlayManager::instance()->setOverlayMode(OverlayManager::OverlayMode::ToggleActive);
        return;
    } else if(action == &actTransparent) {
        if(hGrp) {
            Base::StateLocker lock(_saving);
            hGrp->SetBool("Transparent", actTransparent.isChecked());
        }
    }
    OverlayManager::instance()->refresh(this);
}

void OverlayTabWidget::setState(State state, bool user_triggered)
{
    if (_state == state)
        return;
    switch(state) {
    case State::Normal:
        if (_state == State::Hidden) {
            // Only unhide through State::Showing, not State::Normal
            return;
        }
        else if (_state == State::Showing) {
            _state = state;
            return;
        }
        // fall through
    case State::Showing:
        if (user_triggered && !_saving) {
            Base::StateLocker lock(_saving);
            hGrp->SetBool("Closed", false);
        }
        _state = state;
        hide();
        if (dockArea == Qt::RightDockWidgetArea)
            setTabPosition(East);
        else if (dockArea == Qt::BottomDockWidgetArea)
            setTabPosition(South);
        if (this->count() == 1)
            tabBar()->hide();
        _graphicsEffectTab->setEnabled(false);
        titleBar->show();
        splitter->show();
        if (state == State::Showing)
            OverlayManager::instance()->refresh(this);
        break;
    case State::Hint:
        if (_state == State::HintHidden || _state == State::Hidden)
            break;
        _state = state;
        if (this->count() && OverlayParams::getDockOverlayHintTabBar()) {
            tabBar()->setToolTip(proxyWidget->toolTip());
            tabBar()->show();
            titleBar->hide();
            splitter->hide();
            _graphicsEffectTab->setEnabled(true);
            show();
            raise();
            proxyWidget->raise();
            if (dockArea == Qt::RightDockWidgetArea)
                setTabPosition(West);
            else if (dockArea == Qt::BottomDockWidgetArea)
                setTabPosition(North);
            OverlayManager::instance()->refresh(this);
        }
        break;
    case State::HintHidden:
        if (_state != State::Hidden)
            _state = state;
        proxyWidget->hide();
        hide();
        _graphicsEffectTab->setEnabled(true);
        break;
    case State::Hidden:
        if (user_triggered && !_saving) {
            Base::StateLocker lock(_saving);
            hGrp->SetBool("Closed", true);
        }
        startHide();
        _state = state;
        break;
    default:
        break;
    }
}

bool OverlayTabWidget::checkAutoHide() const
{
    if(autoMode == AutoMode::AutoHide)
        return true;

    if(OverlayParams::getDockOverlayAutoView()) {
        auto view = getMainWindow()->activeWindow();
        if (!view) return true;
        if (!view->onHasMsg("AllowsOverlayOnHover"))
            return true;
        if(!view->onHasMsg("CanPan")
                && view->parentWidget()
                && view->parentWidget()->isMaximized())
            return true;
    }

    if(autoMode == AutoMode::EditShow) {
        return !Application::Instance->editDocument() 
            && (!Control().taskPanel() || Control().taskPanel()->isEmpty(false));
    }

    if(autoMode == AutoMode::EditHide && Application::Instance->editDocument())
        return true;

    return false;
}

void OverlayTabWidget::leaveEvent(QEvent*)
{
    if (titleBar && QWidget::mouseGrabber() == titleBar)
        return;
    OverlayManager::instance()->refresh();
}

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
void OverlayTabWidget::enterEvent(QEvent*)
#else
void OverlayTabWidget::enterEvent(QEnterEvent*)
#endif
{
    revealTime = QTime();
    OverlayManager::instance()->refresh();
}

void OverlayTabWidget::setRevealTime(const QTime &time)
{
    revealTime = time;
}

namespace {
// A style sheet set again, the same text, re-polishes the widget and every
// widget in it: a button box lays its buttons out at the unstyled size and
// back, and a paint in between shows them jump -- each time a hover shows or
// hides an overlay's title bar (306). So it is set only when it differs
void setStyleSheetIfChanged(QWidget *widget, const QString &sheet)
{
    if (widget->styleSheet() != sheet)
        widget->setStyleSheet(sheet);
}
}

namespace
{
/** In the overlay look the frame of a list, a tree or a text has no ground: Qt's
 * windows11 style fills a frame with that of a list, and all of it stood on that
 * over the 3D view (registers 1520 and 1533). What fills its dock draws no frame
 * at all -- not by the frame's shape, which would move what is in it; for one
 * inside a panel the frame shows where it ends, and is drawn as a line.
 */
class ClearFrame: public QObject
{
public:
    static void set(QWidget *widget, bool on)
    {
        if (!qobject_cast<QAbstractScrollArea*>(widget))
            return;
        static ClearFrame *one = new ClearFrame(qApp);
        widget->removeEventFilter(one);
        if (on)
            widget->installEventFilter(one);
    }

protected:
    bool eventFilter(QObject *o, QEvent *ev) override
    {
        // the frame's own paint event: what is in it is painted by the viewport's
        if (ev->type() != QEvent::Paint)
            return false;
        auto area = qobject_cast<QAbstractScrollArea*>(o);
        if (!area || !area->testAttribute(Qt::WA_NoSystemBackground))
            return false;
        if (area->frameShape() == QFrame::NoFrame)
            return false;
        if (fillsDock(area))
            return true;
        QStyleOptionFrame opt;
        opt.initFrom(area);
        opt.rect = area->frameRect();
        opt.frameShape = area->frameShape();
        opt.lineWidth = area->frameWidth();
        opt.midLineWidth = area->midLineWidth();
        if (area->frameShadow() == QFrame::Sunken)
            opt.state |= QStyle::State_Sunken;
        else if (area->frameShadow() == QFrame::Raised)
            opt.state |= QStyle::State_Raised;
        opt.palette.setBrush(QPalette::Base, Qt::transparent);
        QPainter painter(area);
        area->style()->drawControl(QStyle::CE_ShapedFrame, &opt, &painter, area);
        return true;
    }

private:
    using QObject::QObject;

    static bool fillsDock(QAbstractScrollArea *area)
    {
        return qobject_cast<TreeWidget*>(area)
            || qobject_cast<PropertyEditor::PropertyEditor*>(area)
            || qobject_cast<PythonConsole*>(area)
            || qobject_cast<DockWnd::ReportOutput*>(area)
            || area->metaObject() == &QScrollArea::staticMetaObject;  // a task panel's page
    }
};

/** The ground the report view's lines have, behind the text of a widget that
 * paints none of its own -- a label, a check box's or a radio button's text,
 * a group box's title, a tab's label, a read-only line edit -- in a
 * see-through overlay (register 479). The overlays are see-through over any
 * view because the items and the text views back their text
 * (docs/HandsOnQueue.md entries 98 and 120); text with no ground stood on
 * whatever lay under the panel, and over a TechDraw page in Dark that was
 * light ink on the sheet's white (contrast 1.14). Painted before the widget
 * paints itself, in its own paint event; gated as the report view's is, on
 * the overlay look (WA_NoSystemBackground).
 */
class TextGround: public QObject
{
public:
    static TextGround *instance()
    {
        static TextGround *one = new TextGround(qApp);
        return one;
    }

    /// Whether \a widget shows text with no ground of its own
    static bool wants(QWidget *widget)
    {
        // The selection view's pick list check box has a ground of its own in
        // an overlay, the column header's at the overlay's opacity
        // (headerAtOverlayAlpha() in OverlayManager.cpp, entry 138); a text
        // ground under its text made that opaque (GuiOverlayHeaderGrounds)
        if (widget->objectName() == QLatin1String("SelectionViewPickList"))
            return false;
        if (qobject_cast<QLabel*>(widget) || qobject_cast<QCheckBox*>(widget)
                || qobject_cast<QRadioButton*>(widget) || qobject_cast<QGroupBox*>(widget))
            return true;
        if (auto edit = qobject_cast<QLineEdit*>(widget))
            return edit->isReadOnly();
        // an overlay's own tab bar has its look from the overlay's style sheet
        if (auto bar = qobject_cast<QTabBar*>(widget))
            return !qobject_cast<OverlayTabWidget*>(bar->parentWidget());
        return false;
    }

    static void set(QWidget *widget, bool on)
    {
        if (!wants(widget))
            return;
        widget->removeEventFilter(instance());
        if (on)
            widget->installEventFilter(instance());
    }

protected:
    bool eventFilter(QObject *o, QEvent *ev) override
    {
        if (ev->type() != QEvent::Paint)
            return false;
        auto widget = qobject_cast<QWidget*>(o);
        if (!widget || !widget->testAttribute(Qt::WA_NoSystemBackground))
            return false;
        QBrush ground = OverlayManager::overlayTextGround(QColor(), widget);
        if (ground.style() == Qt::NoBrush)
            return false;
        // Opaque behind a text that has nothing else: at the overlay's 180,
        // a dark ground over a page's white composed to a grey that left the
        // light ink under a contrast of 4.5 (4.04 measured), and at 200 an
        // inactive tab's dimmer ink (175) over the white stood on 102, a
        // contrast of 2.6 -- only the ground itself (60) gives 5.0. The text's
        // rectangle alone is covered; the report view's lines keep the
        // overlay's own see-through ground (register 479)
        constexpr int LeastAlpha = 255;
        QColor colour = ground.color();
        if (colour.alpha() < LeastAlpha) {
            colour.setAlpha(LeastAlpha);
            ground.setColor(colour);
        }
        QVector<QRect> rects;
        textRects(widget, rects);
        if (rects.isEmpty())
            return false;
        QPainter painter(widget);
        for (const QRect &r : rects)
            painter.fillRect(r.adjusted(-2, 0, 2, 0), ground);
        return false;
    }

private:
    using QObject::QObject;

    static void textRects(QWidget *widget, QVector<QRect> &rects)
    {
        const QFontMetrics fm = widget->fontMetrics();
        if (auto label = qobject_cast<QLabel*>(widget)) {
            if (label->text().isEmpty())
                return;
            const QRect room = label->contentsRect().adjusted(
                label->margin(), label->margin(), -label->margin(), -label->margin());
            int flags = int(label->alignment());
            if (label->wordWrap())
                flags |= Qt::TextWordWrap;
            rects.append(fm.boundingRect(room, flags, label->text()) & label->rect());
        }
        else if (auto button = qobject_cast<QAbstractButton*>(widget)) {
            if (button->text().isEmpty())
                return;
            QStyleOptionButton opt;
            opt.initFrom(button);
            opt.text = button->text();
            const auto element = qobject_cast<QRadioButton*>(button)
                ? QStyle::SE_RadioButtonContents : QStyle::SE_CheckBoxContents;
            const QRect room = button->style()->subElementRect(element, &opt, button);
            rects.append(fm.boundingRect(room, Qt::AlignLeft | Qt::AlignVCenter, button->text())
                         & button->rect());
        }
        else if (auto group = qobject_cast<QGroupBox*>(widget)) {
            if (group->title().isEmpty())
                return;
            QStyleOptionGroupBox opt;
            opt.initFrom(group);
            opt.text = group->title();
            opt.textAlignment = group->alignment();
            opt.subControls = QStyle::SC_GroupBoxLabel;
            if (group->isCheckable())
                opt.subControls |= QStyle::SC_GroupBoxCheckBox;
            rects.append(group->style()->subControlRect(QStyle::CC_GroupBox, &opt,
                                                        QStyle::SC_GroupBoxLabel, group));
        }
        else if (auto bar = qobject_cast<QTabBar*>(widget)) {
            for (int i = 0; i < bar->count(); ++i) {
                if (!bar->tabText(i).isEmpty())
                    rects.append(bar->tabRect(i));
            }
        }
        else if (auto edit = qobject_cast<QLineEdit*>(widget)) {
            if (!edit->text().isEmpty())
                rects.append(edit->rect());
        }
    }
};
}  // namespace

void OverlayTabWidget::_setOverlayMode(QWidget *widget, OverlayOption option)
{
    if(!widget)
        return;

#if QT_VERSION>QT_VERSION_CHECK(5,12,2) && QT_VERSION < QT_VERSION_CHECK(5,12,6)
    // Work around Qt bug https://bugreports.qt.io/browse/QTBUG-77006
    widget->setStyleSheet(OverlayManager::instance()->getStyleSheet());
#endif

    if (auto editor = qobject_cast<PropertyEditor::PropertyEditor*>(widget))
        editor->setOverlayLook(option != OverlayOption::Disable);

    if (qobject_cast<QScrollBar*>(widget)) {
        auto parent = widget->parentWidget();
        if (parent) {
            parent = parent->parentWidget();
            if (qobject_cast<PropertyEditor::PropertyEditor*>(parent)) {
                auto scrollArea = static_cast<QAbstractScrollArea*>(parent);
                if (scrollArea->verticalScrollBar() == widget) {
                    if (!OverlayParams::getDockOverlayHidePropertyViewScrollBar()
                            || option == OverlayOption::Disable)
                        setStyleSheetIfChanged(widget, QString());
                    else {
                        static QString _style = QStringLiteral("*{width:0}");
                        setStyleSheetIfChanged(widget, _style);
                    }
                }
            }
            auto treeView = qobject_cast<TreeWidget*>(parent);
            if (treeView) {
                auto scrollArea = static_cast<QAbstractScrollArea*>(parent);
                if (scrollArea->verticalScrollBar() == widget) {
                    if (!TreeParams::getHideScrollBarInOverlay()
                            || option == OverlayOption::Disable)
                        setStyleSheetIfChanged(widget, QString());
                    else {
                        static QString _style = QStringLiteral("*{width:0}");
                        setStyleSheetIfChanged(widget, _style);
                    }
                }
            }

            if (treeView) {
                auto header = treeView->header();
                if (!TreeParams::getHideHeaderView() || option==OverlayOption::Disable)
                    setStyleSheetIfChanged(header, QString());
                else {
                    static QString _style = QStringLiteral(
                            "QHeaderView:section {"
                              "height: 0px;"
                              "background-color: transparent;"
                              "padding: 0px;"
                              "border: transparent;}");
                    setStyleSheetIfChanged(header, _style);
                }
            }
        }
    }

    auto tabbar = qobject_cast<QTabBar*>(widget);
    if(tabbar) {

        // OverlayManager::instance()->getHideTab() will never return true. It
        // was used for onStylesheet, which has since been removed
#if 0
        if(!tabbar->autoHide() || tabbar->count()>1) {
            if(!OverlayManager::instance()->getHideTab())
                tabbar->setVisible(true);
            else
                tabbar->setVisible(option == OverlayOption::Disable
                        || (option == OverlayOption::ShowTab && tabbar->count()>1));
            return;
        }
#endif
    }

    if (!qobject_cast<QScrollArea*>(widget)
            || !qobject_cast<Dialog::Clipping*>(widget->parentWidget())) {
        if(option != OverlayOption::Disable) {
            widget->setWindowFlags(widget->windowFlags() | Qt::FramelessWindowHint);
        } else {
            widget->setWindowFlags(widget->windowFlags() & ~Qt::FramelessWindowHint);
        }
        widget->setAttribute(Qt::WA_NoSystemBackground, option != OverlayOption::Disable);
        widget->setAttribute(Qt::WA_TranslucentBackground, option != OverlayOption::Disable);
    }
    TextGround::set(widget, option != OverlayOption::Disable);
    ClearFrame::set(widget, option != OverlayOption::Disable);
}

void OverlayTabWidget::setOverlayMode(QWidget *widget, OverlayOption option)
{
    if(!widget || (qobject_cast<QDialog*>(widget)
                        && !qobject_cast<Dialog::Clipping*>(widget))
               || qobject_cast<TaskView::TaskBox*>(widget))
        return;

    if(widget != tabBar()) {
        if(OverlayParams::getDockOverlayAutoMouseThrough()
                && option == OverlayOption::ShowTab) {
            widget->setMouseTracking(true);
        }
    }

    // A window of its own, a popup of the panel, keeps its look: it is not laid
    // over the view with it, and an open one is hidden by having its flags set,
    // which the keyboard coming to the panel did to it (register 1129)
    if(widget != this && widget->isWindow())
        return;

    _setOverlayMode(widget, option);

    if(qobject_cast<QComboBox*>(widget)) {
        // do not set child QAbstractItemView of QComboBox, otherwise the drop down box
        // won't be shown
        return;
    }
    for(auto child : widget->children())
        setOverlayMode(qobject_cast<QWidget*>(child), option);
}

void OverlayTabWidget::applyOverlayLook(QWidget *widget, bool enable)
{
    if(!widget || (qobject_cast<QDialog*>(widget)
                        && !qobject_cast<Dialog::Clipping*>(widget))
               || qobject_cast<TaskView::TaskBox*>(widget))
        return;

    _setOverlayMode(widget, enable ? OverlayOption::Enable : OverlayOption::Disable);

    if(qobject_cast<QComboBox*>(widget))
        return;
    for(auto child : widget->children())
        applyOverlayLook(qobject_cast<QWidget*>(child), enable);
}

void OverlayTabWidget::setTransparent(bool enable)
{
    if(actTransparent.isChecked() == enable)
        return;
    if(hGrp) {
        Base::StateLocker lock(_saving);
        hGrp->SetBool("Transparent", enable);
    }
    actTransparent.setChecked(enable);
    OverlayManager::instance()->refresh(this);
}

bool OverlayTabWidget::isTransparent() const
{
    // The eye alone. A panel was made opaque as well while the active view
    // was a maximized one that cannot be panned -- a spreadsheet, a page --
    // whose own content the panel's text would have been lost over; the
    // items' and the text views' own grounds read on any view now
    // (docs/HandsOnQueue.md entries 98 and 120: "with item background
    // feature, we can enable transparency mode in all cases").
    return actTransparent.isChecked();
}

bool OverlayTabWidget::isOverlaid(QueryOption option) const
{
    if (option != QueryOption::QueryOverlay
            && currentTransparent != isTransparent())
        return option == QueryOption::TransparencyChanged;
    return overlaid;
}

void OverlayTabWidget::setAutoMode(AutoMode mode)
{
    if (autoMode == mode)
        return;
    autoMode = mode;

    if (hGrp) {
        bool autohide = false, editshow = false, edithide = false, taskshow = false;
        switch (mode) {
        case AutoMode::AutoHide:
            autohide = true;
            break;
        case AutoMode::EditShow:
            editshow = true;
            break;
        case AutoMode::EditHide:
            edithide = true;
            break;
        case AutoMode::TaskShow:
            taskshow = true;
            break;
        default:
            break;
        }
        Base::StateLocker lock(_saving);
        hGrp->SetBool("AutoHide", autohide);
        hGrp->SetBool("EditShow", editshow);
        hGrp->SetBool("EditHide", edithide);
        hGrp->SetBool("TaskShow", taskshow);
    }
    syncAutoMode();
    OverlayManager::instance()->refresh(this);
}

QDockWidget *OverlayTabWidget::currentDockWidget() const
{
    int index = -1;
    for(int size : splitter->sizes()) {
        ++index;
        if(size>0)
            return dockWidget(index);
    }
    return dockWidget(currentIndex());
}

QDockWidget *OverlayTabWidget::dockWidget(int index) const
{
    if(index < 0 || index >= splitter->count())
        return nullptr;
    return qobject_cast<QDockWidget*>(splitter->widget(index));
}

void OverlayTabWidget::updateSplitterHandles()
{
    if (overlaid || _state > State::Normal)
        return;
    for (int i=0, c=splitter->count(); i<c; ++i) {
        auto handle = qobject_cast<OverlaySplitterHandle*>(splitter->handle(i));
        if (handle)
            handle->showTitle(true);
    }
}

bool OverlayTabWidget::onEscape()
{
    if (getState() == OverlayTabWidget::State::Hint
            || getState() == OverlayTabWidget::State::Hidden) {
        setState(OverlayTabWidget::State::HintHidden);
        return false;
    }
    if (!isVisible())
        return false;
    if (titleBar->isVisible() && titleBar->underMouse()) {
        titleBar->hide();
        return true;
    }
    for (int i=0, c=splitter->count(); i<c; ++i) {
        auto handle = qobject_cast<OverlaySplitterHandle*>(splitter->handle(i));
        if (handle->isVisible() && handle->underMouse()) {
            handle->showTitle(false);
            return true;
        }
    }
    return false;
}

void OverlayTabWidget::setOverlayMode(bool enable)
{
    overlaid = enable;

    if(!isVisible() || !count())
        return;

    Base::StateLocker guard(OverlayManager::instance()->_changingOverlayMode);

    touched = false;

    if (_state <= State::Normal) {
        titleBar->setVisible(!enable || OverlayManager::instance()->isMouseTransparent());
        for (int i=0, c=splitter->count(); i<c; ++i) {
            auto handle = qobject_cast<OverlaySplitterHandle*>(splitter->handle(i));
            if (handle)
                handle->showTitle(!enable);
        }
    }

    QString stylesheet;
    stylesheet = OverlayManager::instance()->getStyleSheet(this);
    currentTransparent = isTransparent();

    OverlayOption option;
    if(!enable && isTransparent()) {
        option = OverlayOption::ShowTab;
    } else if (enable
            && !isTransparent()
            && (autoMode == AutoMode::EditShow || autoMode == AutoMode::AutoHide)) {
        option = OverlayOption::Disable;
    } else {
        option = enable?OverlayOption::Enable:OverlayOption::Disable;
    }

    setStyleSheetIfChanged(proxyWidget, stylesheet);
    setStyleSheetIfChanged(this, stylesheet);
    setOverlayMode(this, option);
    OverlayManager::updateScrollBars(this);

    _graphicsEffect->setEnabled(outlinesText() && (enable || isTransparent()));

    if (_state == State::Hint && OverlayParams::getDockOverlayHintTabBar()) {
        tabBar()->setToolTip(proxyWidget->toolTip());
        tabBar()->show();
    } else if (OverlayParams::getDockOverlayHideTabBar() || count()==1) {
        tabBar()->hide();
    } else {
        tabBar()->setToolTip(QString());
        tabBar()->setVisible(!enable || !OverlayManager::instance()->getHideTab());
    }

    setRect(rectOverlay);
}

const QRect &OverlayTabWidget::getRect()
{
    return rectOverlay;
}

bool OverlayTabWidget::getAutoHideRect(QRect &rect) const
{
    rect = rectOverlay;
    int hintWidth = OverlayParams::getDockOverlayHintSize();
    switch(dockArea) {
    case Qt::LeftDockWidgetArea:
    case Qt::RightDockWidgetArea:
        if (_TopOverlay->isVisible() && _TopOverlay->_state <= State::Normal)
            rect.setTop(std::max(rect.top(), _TopOverlay->rectOverlay.bottom()));
        if (dockArea == Qt::RightDockWidgetArea)
            rect.setLeft(rect.left() + std::max(rect.width()-hintWidth,0));
        else
            rect.setRight(rect.right() - std::max(rect.width()-hintWidth,0));
        break;
    case Qt::TopDockWidgetArea:
    case Qt::BottomDockWidgetArea:
        if (_LeftOverlay->isVisible() && _LeftOverlay->_state <= State::Normal)
            rect.setLeft(std::max(rect.left(),_LeftOverlay->rectOverlay.right()));
        if (dockArea == Qt::TopDockWidgetArea)
            rect.setBottom(rect.bottom() - std::max(rect.height()-hintWidth,0));
        else {
            rect.setTop(rect.top() + std::max(rect.height()-hintWidth,0));
            if (_RightOverlay->isVisible() && _RightOverlay->_state <= State::Normal) {
                QPoint offset = getMainWindow()->getMdiArea()->pos();
                rect.setRight(std::min(rect.right(), _RightOverlay->x()-offset.x()));
            }
        }
        break;
    default:
        break;
    }
    return _state != State::Showing && overlaid && checkAutoHide();
}

void OverlayTabWidget::setOffset(const QSize &ofs)
{
    if(offset != ofs) {
        offset = ofs;
        if(hGrp) {
            Base::StateLocker lock(_saving);
            hGrp->SetInt("Offset1", ofs.width());
            hGrp->SetInt("Offset3", ofs.height());
        }
    }
}

void OverlayTabWidget::setSizeDelta(int delta)
{
    if(sizeDelta != delta) {
        if(hGrp) {
            Base::StateLocker lock(_saving);
            hGrp->SetInt("Offset2", delta);
        }
        sizeDelta = delta;
    }
}

void OverlayTabWidget::setRect(QRect rect)
{
    if(busy || !parentWidget() || !getMainWindow() || !getMainWindow()->getMdiArea())
        return;

    if (rect.width() == 0)
        rect.setWidth(OverlayParams::getDockOverlayMinimumSize()*3);
    if (rect.height() == 0)
        rect.setHeight(OverlayParams::getDockOverlayMinimumSize()*3);

    switch(dockArea) {
    case Qt::LeftDockWidgetArea:
        rect.moveLeft(0);
        if (rect.width() < OverlayParams::getDockOverlayMinimumSize())
            rect.setWidth(OverlayParams::getDockOverlayMinimumSize());
        break;
    case Qt::RightDockWidgetArea:
        if (rect.width() < OverlayParams::getDockOverlayMinimumSize())
            rect.setLeft(rect.right()-OverlayParams::getDockOverlayMinimumSize());
        break;
    case Qt::TopDockWidgetArea:
        rect.moveTop(0);
        if (rect.height() < OverlayParams::getDockOverlayMinimumSize())
            rect.setHeight(OverlayParams::getDockOverlayMinimumSize());
        break;
    case Qt::BottomDockWidgetArea:
        if (rect.height() < OverlayParams::getDockOverlayMinimumSize())
            rect.setTop(rect.bottom()-OverlayParams::getDockOverlayMinimumSize());
        break;
    default:
        break;
    }

    // The user's size across, and the size shown: more while a member needs
    // more (fitMembers(), registers 480 and 484), never more than half the
    // view area for that, and never saved. The layout pass hands the shown
    // size back as the size asked for: that is the user's size still. A size
    // the user drags to is theirs, wider than the need too.
    const bool sideways = dockArea == Qt::LeftDockWidgetArea
        || dockArea == Qt::RightDockWidgetArea;
    int asked = sideways ? rect.width() : rect.height();
    if (_shownAcross && asked == _shownAcross && _userAcross > 0)
        asked = _userAcross;
    QSize userSize = rect.size();
    if (sideways)
        userSize.setWidth(asked);
    else
        userSize.setHeight(asked);
    int shown = asked;
    if (_acrossNeed > asked) {
        const QSize area = getMainWindow()->getMdiArea()->size();
        const int cap = (sideways ? area.width() : area.height()) / 2;
        shown = std::max(asked, std::min(_acrossNeed, cap));
    }
    _userAcross = asked;
    _shownAcross = shown != asked ? shown : 0;
    switch (dockArea) {
    case Qt::LeftDockWidgetArea:
        rect.setWidth(shown);
        break;
    case Qt::RightDockWidgetArea:
        rect.setLeft(rect.right() + 1 - shown);
        break;
    case Qt::TopDockWidgetArea:
        rect.setHeight(shown);
        break;
    case Qt::BottomDockWidgetArea:
        rect.setTop(rect.bottom() + 1 - shown);
        break;
    default:
        break;
    }

    if(hGrp && userSize != _userSize) {
        Base::StateLocker lock(_saving);
        hGrp->SetInt("Width", userSize.width());
        hGrp->SetInt("Height", userSize.height());
    }
    _userSize = userSize;
    rectOverlay = rect;

    QPoint offset = getMainWindow()->getMdiArea()->pos();

    if(getAutoHideRect(rect) || _state == State::Hint || _state == State::Hidden) {
        QRect rectHint = rect;
        if (_state != State::Hint && _state != State::Hidden)
            startHide();
        else if (count() && OverlayParams::getDockOverlayHintTabBar()) {
            switch(dockArea) {
            case Qt::LeftDockWidgetArea: 
            case Qt::RightDockWidgetArea: 
                if (dockArea == Qt::LeftDockWidgetArea)
                    rect.setWidth(tabBar()->width());
                else
                    rect.setLeft(rect.left() + rect.width() - tabBar()->width());
                rect.setHeight(std::max(rect.height(), 
                            tabBar()->y() + tabBar()->sizeHint().height() + 5));
                break;
            case Qt::BottomDockWidgetArea: 
            case Qt::TopDockWidgetArea: 
                if (dockArea == Qt::TopDockWidgetArea)
                    rect.setHeight(tabBar()->height());
                else
                    rect.setTop(rect.top() + rect.height() - tabBar()->height());
                rect.setWidth(std::max(rect.width(),
                            tabBar()->x() + tabBar()->sizeHint().width() + 5));
                break;
            default:
                break;
            }

            setGeometry(rect.translated(offset));
        }
        proxyWidget->setGeometry(rectHint.translated(offset));
        if (count()) {
            proxyWidget->show();
            proxyWidget->raise();
        } else
            proxyWidget->hide();

    } else {
        setGeometry(rectOverlay.translated(offset));

        for(int i=0, count=splitter->count(); i<count; ++i)
            splitter->widget(i)->show();

        if(!isVisible() && count()) {
            proxyWidget->hide();
            startShow();
        }
    }
}

void OverlayTabWidget::addWidget(QDockWidget *dock, const QString &title)
{
    if (!getMainWindow() || !getMainWindow()->getMdiArea())
        return;
    // A panel in here already keeps its one tab (register 633): restore(),
    // the one caller that did not check, added the Combo View a second time
    // at start-up, two tabs for one splitter member. Taken out, the panel
    // took one tab; the other stayed with no panel behind it, and every F4
    // after docked all.
    if (dockWidgetIndex(dock) >= 0)
        return;

    OverlayManager::instance()->registerDockWidget(dock->objectName(), this);

    OverlayManager::setFocusView();
    getMainWindow()->removeDockWidget(dock);

    auto titleWidget = dock->titleBarWidget();
    if(titleWidget && titleWidget->objectName()==QStringLiteral("OverlayTitle")) {
        // replace the title bar with an invisible widget to hide it. The
        // OverlayTabWidget uses its own title bar for all docks.
        auto w = new QWidget();
        w->setObjectName(QStringLiteral("OverlayTitle"));
        dock->setTitleBarWidget(w);
        w->hide();
        titleWidget->deleteLater();
    }

    dock->show();
    splitter->addWidget(dock);
    dock->installEventFilter(this);
    auto dummyWidget = new QWidget(this);
    addTab(dummyWidget, title);
    connect(dock, &QObject::destroyed, dummyWidget, &QObject::deleteLater);

    dock->setFeatures(dock->features() & ~QDockWidget::DockWidgetFloatable);
    if(count() == 1) {
        QRect rect = dock->geometry();
        QSize sizeMain = getMainWindow()->getMdiArea()->size();
        switch(dockArea) {
        case Qt::LeftDockWidgetArea:
        case Qt::RightDockWidgetArea:
            // A dock the task view widened, for its idle commands or for a
            // dialog: the width it had before is the user's, the size across
            // kept here and saved. The widened one, taken for it, laid an
            // idle panel over 270 px of the 3D view for a box asking 113
            // (register 771)
            for (const TaskView::TaskView *view : dock->findChildren<TaskView::TaskView*>()) {
                const int own = view->userDockWidth();
                if (own > 0 && own < rect.width())
                    rect.setWidth(own);
            }
            if (rect.width() > sizeMain.width()/3)
                rect.setWidth(sizeMain.width()/3);
            break;
        case Qt::TopDockWidgetArea:
        case Qt::BottomDockWidgetArea:
            if (rect.height() > sizeMain.height()/3)
                rect.setHeight(sizeMain.height()/3);
            break;
        default:
            break;
        }
        setRect(rect);
    }

    // The see-through look is given to the widgets the tab widget holds at
    // the moment its mode is set. A dock that comes after that has none of
    // it -- solid among see-through neighbours, until the pointer has come
    // into the tab widget and left it -- so the mode is set again on the
    // manager's next turn (docs/HandsOnQueue.md entry 69).
    touch();

    // A dock named in the stored Widgets that comes after the restore: the
    // stored split given again by name, its size with it, before it is saved
    _pendingDocks.erase(dock->objectName());
    if (_storedSizes.count(dock->objectName()))
        splitter->setSizes(storedSizes());
    saveTabs();
    fitMembers();
}

bool OverlayTabWidget::laidOut() const
{
    if (!isVisible() && !_shownLaidOut)
        return false;
    int room = 0;
    for (int s : splitter->sizes())
        room += std::max(s, 0);
    return room > 0;
}

void OverlayTabWidget::noteShown()
{
    if (_shownLaidOut || !isVisible())
        return;
    int room = 0;
    for (int s : splitter->sizes())
        room += std::max(s, 0);
    _shownLaidOut = room > 0;
}

void OverlayTabWidget::applyPendingSizes()
{
    // pending sizes are given first: the panel counts as shown after them
    if (!_sizesPending) {
        noteShown();
        return;
    }
    if (!isVisible() || !laidOut())
        return;
    _sizesPending = false;
    if (!_storedSizes.empty())
        splitter->setSizes(storedSizes());
    noteShown();
    saveTabs();
}

void OverlayTabWidget::showEvent(QShowEvent *ev)
{
    QTabWidget::showEvent(ev);
    // the splitter is laid out after the show: given its sizes then
    QTimer::singleShot(0, this, [this]() { applyPendingSizes(); });
}

QList<int> OverlayTabWidget::storedSizes() const
{
    QList<int> sizes;
    for (int i = 0, c = splitter->count(); i < c; ++i) {
        auto dock = qobject_cast<QDockWidget*>(splitter->widget(i));
        auto it = dock ? _storedSizes.find(dock->objectName()) : _storedSizes.end();
        sizes.append(it != _storedSizes.end() ? it->second : 0);
    }
    return sizes;
}

int OverlayTabWidget::dockWidgetIndex(QDockWidget *dock) const
{
    return splitter->indexOf(dock);
}

void OverlayTabWidget::removeWidget(QDockWidget *dock, QDockWidget *lastDock)
{
    int index = dockWidgetIndex(dock);
    if(index < 0)
        return;

    OverlayManager::instance()->unregisterDockWidget(dock->objectName(), this);

    dock->removeEventFilter(this);
    // Docked or floating again, it has its own layout's constraint and its
    // own minimum back, whatever this overlay's room was
    restoreMinimum(dock);

    OverlayManager::setFocusView();
    dock->show();
    if(lastDock)
        getMainWindow()->tabifyDockWidget(lastDock, dock);
    else
        getMainWindow()->addDockWidget(dockArea, dock);

    auto w = this->widget(index);
    removeTab(index);
    w->deleteLater();

    if(!count())
        hide();

    w = dock->titleBarWidget();
    if(w && w->objectName() == QStringLiteral("OverlayTitle")) {
        dock->setTitleBarWidget(nullptr);
        w->deleteLater();
    }
    OverlayManager::instance()->setupTitleBar(dock);

    dock->setFeatures(dock->features() | QDockWidget::DockWidgetFloatable);

    setOverlayMode(dock, OverlayOption::Disable);
    OverlayManager::updateScrollBars(dock);

    // Given to the main window it is hidden, and Qt shows it in a later turn
    // of the event loop. Hidden and in no overlay is what a panel the user
    // closed is, and as that it was taken by whoever asked in between: the
    // save of the window settings, Qt's own state in it, had the panel closed
    // for the next theme and the next start (register 991), and a task panel
    // opened just then closed the Combo View. So it is shown here
    dock->show();

    saveTabs();
    fitMembers();
}

void OverlayTabWidget::resizeEvent(QResizeEvent *ev)
{
    QTabWidget::resizeEvent(ev);
    applyPendingSizes();
    // Tabs asked for before the panel had room: laid out now, and stored
    if (_tabsPending && layOutAsTabs(currentIndex()))
        saveTabs();
    if (_state <= State::Normal)
        timer.start(10);
}

int OverlayTabWidget::tabRoom() const
{
    if (count() == 1)
        return 0;
    if (dockArea == Qt::LeftDockWidgetArea || dockArea == Qt::RightDockWidgetArea)
        return tabBar()->width();
    return tabBar()->height();
}

void OverlayTabWidget::setupLayout()
{
    if (_state > State::Normal)
        return;

    tabSize = tabRoom();
    int titleBarSize = widgetMinSize(this, true);
    QRect rect, rectTitle;
    switch(tabPosition()) {
    case West:
        rectTitle = QRect(tabSize, 0, this->width()-tabSize, titleBarSize);
        rect = QRect(rectTitle.left(), rectTitle.bottom(),
                     rectTitle.width(), this->height()-rectTitle.height());
        break;
    case East:
        rectTitle = QRect(0, 0, this->width()-tabSize, titleBarSize);
        rect = QRect(rectTitle.left(), rectTitle.bottom(),
                     rectTitle.width(), this->height()-rectTitle.height());
        break;
    case North:
        rectTitle = QRect(0, tabSize, titleBarSize, this->height()-tabSize);
        rect = QRect(rectTitle.right(), rectTitle.top(),
                     this->width()-rectTitle.width(), rectTitle.height());
        break;
    case South:
        rectTitle = QRect(0, 0, titleBarSize, this->height()-tabSize);
        rect = QRect(rectTitle.right(), rectTitle.top(),
                     this->width()-rectTitle.width(), rectTitle.height());
        break;
    }
    if (_animation != 0.0) {
        switch(dockArea) {
        case Qt::LeftDockWidgetArea:
            rect.moveLeft(rect.left() - _animation * rect.width());
            break;
        case Qt::RightDockWidgetArea:
            rect.moveLeft(rect.left() + _animation * rect.width());
            break;
        case Qt::TopDockWidgetArea:
            rect.moveTop(rect.top() - _animation * rect.height());
            break;
        case Qt::BottomDockWidgetArea:
            rect.moveTop(rect.top() + _animation * rect.height());
            break;
        default:
            break;
        }
    }
    splitter->setGeometry(rect);
    titleBar->setGeometry(rectTitle);
}

void OverlayTabWidget::setCurrent(QDockWidget *widget)
{
    int index = dockWidgetIndex(widget);
    if(index >= 0) 
        setCurrentIndex(index);
}

void OverlayTabWidget::onSplitterResize(int index)
{
    // the splitter moved: the user's layout, as a tab picked is
    _sizesPending = false;
    const auto &sizes = splitter->sizes();
    if (index >= 0 && index < sizes.count()) {
        if (sizes[index] == 0) {
            if (currentIndex() == index) {
                bool done = false;
                for (int i=index+1; i<sizes.count(); ++i) {
                    if (sizes[i] > 0) {
                        setCurrentIndex(i);
                        done = true;
                        break;
                    }
                }
                if (!done) {
                    for (int i=index-1; i>=0 ;--i) {
                        if (sizes[i] > 0) {
                            setCurrentIndex(i);
                            break;
                        }
                    }
                }
            }
        } else
            setCurrentIndex(index);
    }

    saveTabs();
}

bool OverlayTabWidget::layOutAsTabs(int index)
{
    auto sizes = splitter->sizes();
    const int size = splitter->orientation() == Qt::Vertical
        ? height() - tabBar()->height()
        : width() - tabBar()->width();
    if (size <= 0 || sizes.isEmpty())
        return false;
    int i = 0;
    for (auto& s : sizes)
        s = i++ == index ? size : 0;
    splitter->setSizes(sizes);
    _tabsPending = false;
    return true;
}

void OverlayTabWidget::onCurrentChanged(int index)
{
    // a tab the user picks is the user's layout: no stored sizes are to come
    // over it (a panel shown with no room kept them pending, and the pick
    // was not saved: register 484)
    _sizesPending = false;
    setState(State::Showing);

    // With no room yet, laid out once there is (resizeEvent)
    if (!layOutAsTabs(index))
        _tabsPending = true;
    onSplitterResize(index);
    saveTabs();
}

void OverlayTabWidget::onSizeGripMove(const QPoint &p)
{
    if (!getMainWindow() || !getMainWindow()->getMdiArea())
        return;

    QPoint pos = mapFromGlobal(p) + this->pos();
    QPoint offset = getMainWindow()->getMdiArea()->pos();
    QRect rect = this->rectOverlay.translated(offset);

    switch(dockArea) {
    case Qt::LeftDockWidgetArea:
        if (pos.x() - rect.left() < OverlayParams::getDockOverlayMinimumSize())
            return;
        rect.setRight(pos.x());
        break;
    case Qt::RightDockWidgetArea:
        if (rect.right() - pos.x() < OverlayParams::getDockOverlayMinimumSize())
            return;
        rect.setLeft(pos.x());
        break;
    case Qt::TopDockWidgetArea:
        if (pos.y() - rect.top() < OverlayParams::getDockOverlayMinimumSize())
            return;
        rect.setBottom(pos.y());
        break;
    default:
        if (rect.bottom() - pos.y() < OverlayParams::getDockOverlayMinimumSize())
            return;
        rect.setTop(pos.y());
        break;
    }
    if (!_acrossDragged) {
        _acrossDragged = true;
        if (hGrp) {
            Base::StateLocker lock(_saving);
            hGrp->SetBool("SizeDragged", true);
        }
        queueFit();
    }
    this->setRect(rect.translated(-offset));
    OverlayManager::instance()->refresh();
}

QLayoutItem *OverlayTabWidget::prepareTitleWidget(QWidget *widget, const QList<QAction*> &actions)
{
    bool vertical = false;
    QBoxLayout *layout = nullptr;
    auto parent = widget->parentWidget();
    auto tabWidget = qobject_cast<OverlayTabWidget*>(parent);
    if(!tabWidget && parent)
        tabWidget = qobject_cast<OverlayTabWidget*>(parent->parentWidget());

    if(!tabWidget) {
        layout = new QBoxLayout(QBoxLayout::LeftToRight, widget); 
    } else {
        switch(tabWidget->getDockArea()) {
            case Qt::LeftDockWidgetArea:
                layout = new QBoxLayout(QBoxLayout::LeftToRight, widget); 
                break;
            case Qt::RightDockWidgetArea:
                layout = new QBoxLayout(QBoxLayout::RightToLeft, widget); 
                break;
            case Qt::TopDockWidgetArea:
                layout = new QBoxLayout(QBoxLayout::TopToBottom, widget); 
                vertical = true;
                break;
            case Qt::BottomDockWidgetArea:
                layout = new QBoxLayout(QBoxLayout::BottomToTop, widget); 
                vertical = true;
                break;
            default:
                break;
        }
    }

    layout->addSpacing(5);
    layout->setContentsMargins(1,1,1,1);
    int buttonSize = widgetMinSize(widget);
    auto spacer = new QSpacerItem(buttonSize,buttonSize,
            vertical?QSizePolicy::Minimum:QSizePolicy::Expanding,
            vertical?QSizePolicy::Expanding:QSizePolicy::Minimum);
    layout->addSpacerItem(spacer);

    for(auto action : actions)
        layout->addWidget(OverlayTabWidget::createTitleButton(action, buttonSize));

    if (tabWidget) {
        auto grip = new OverlaySizeGrip(tabWidget, vertical);
        QObject::connect(grip, &OverlaySizeGrip::dragMove,
                tabWidget, &OverlayTabWidget::onSizeGripMove);
        layout->addWidget(grip);
        grip->raise();
    }

    return spacer;
}

// -----------------------------------------------------------

OverlayTitleBar::OverlayTitleBar(QWidget * parent)
    :QWidget(parent) 
{
    setFocusPolicy(Qt::ClickFocus);
    setMouseTracking(true);
    setCursor(Qt::OpenHandCursor);
}

void OverlayTitleBar::setTitleItem(QLayoutItem *item)
{
    titleItem = item;
}

void OverlayTitleBar::paintEvent(QPaintEvent *)
{
    if (!titleItem)
        return;

    QDockWidget *dock = qobject_cast<QDockWidget*>(parentWidget());
    int vertical = false;
    int flags = Qt::AlignCenter;
    if (!dock) {
        OverlayTabWidget *tabWidget = qobject_cast<OverlayTabWidget*>(parentWidget());
        if (tabWidget) {
            switch(tabWidget->getDockArea()) {
            case Qt::TopDockWidgetArea:
                vertical = true;
            // fallthrough
            case Qt::RightDockWidgetArea:
                flags = Qt::AlignRight;
                break;
            case Qt::BottomDockWidgetArea:
                vertical = true;
            // fallthrough
            case Qt::LeftDockWidgetArea:
                flags = Qt::AlignLeft;
                break;
            default:
                break;
            }
            dock = tabWidget->dockWidget(0);
        }
    }
    if (!dock)
        return;

    QPainter painter(this);
    if (qobject_cast<OverlayTabWidget*>(parentWidget()))
        painter.fillRect(this->rect(), painter.background());

    QRect r = titleItem->geometry();
    if (vertical) {
        r = r.transposed();
        painter.translate(r.left(), r.top() + r.width());
        painter.rotate(-90);
        painter.translate(-r.left(), -r.top());
    }

    QString title;
    if (OverlayManager::instance()->isMouseTransparent()) {
        if (timerId == 0)
            timerId = startTimer(500);
        title = blink ? tr("Mouse pass through, ESC to stop") : dock->windowTitle();
    } else {
        if (timerId != 0) {
            killTimer(timerId);
            timerId = 0;
        }
        title = dock->windowTitle();
    }
    QString text = painter.fontMetrics().elidedText(
            title, Qt::ElideRight, r.width());
    painter.drawText(r, flags, text);
}

void OverlayTitleBar::timerEvent(QTimerEvent *ev)
{
    if (timerId == ev->timerId()) {
        update();
        blink = !blink;
    }
}

static inline bool
isNear(const QPoint &a, const QPoint &b, int tol = 16)
{
    QPoint d = a - b;
    return d.x()*d.x() + d.y()*d.y() < tol;
}

void OverlayTitleBar::endDrag()
{
    if (OverlayTabWidget::_Dragging == this) {
        OverlayTabWidget::_Dragging = nullptr;
        setCursor(Qt::OpenHandCursor);
        if (OverlayTabWidget::_DragFrame)
            OverlayTabWidget::_DragFrame->hide();
        OverlayTabWidget::dropDragFloating();
    }
}

void OverlayTitleBar::mouseMoveEvent(QMouseEvent *me)
{
    if (ignoreMouse) {
        if (!(me->buttons() & Qt::LeftButton))
            ignoreMouse = false;
        else {
            me->ignore();
            return;
        }
    }

    if (OverlayTabWidget::_Dragging != this && mouseMovePending && (me->buttons() & Qt::LeftButton)) {
        if (isNear(dragOffset, me->pos()))
            return;
        mouseMovePending = false;
        OverlayTabWidget::_Dragging = this;
    }

    if (OverlayTabWidget::_Dragging != this)
        return;

    if (!(me->buttons() & Qt::LeftButton)) {
        endDrag();
        return;
    }

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    QPoint point = me->globalPos();
#else
    QPoint point = me->globalPosition().toPoint();
#endif

    OverlayManager::instance()->dragDockWidget(point,
                                               parentWidget(),
                                               dragOffset,
                                               dragSize);
}

void OverlayTitleBar::mousePressEvent(QMouseEvent *me)
{
    mouseMovePending = false;
    QWidget *parent = parentWidget();
    if (OverlayTabWidget::_Dragging || !parent || !getMainWindow() || me->button() != Qt::LeftButton)
        return;

    dragSize = parent->size();
    OverlayTabWidget *tabWidget = qobject_cast<OverlayTabWidget*>(parent);
    if (!tabWidget) {
        if(QApplication::queryKeyboardModifiers() == Qt::ShiftModifier) {
            ignoreMouse = true;
            me->ignore();
            return;
        }
    }
    else {
        for (int s : tabWidget->getSplitter()->sizes()) {
            if (!s)
                continue;
            if (tabWidget == OverlayTabWidget::_TopOverlay
                    || tabWidget == OverlayTabWidget::_BottomOverlay) {
                dragSize.setWidth(s + this->width());
                dragSize.setHeight(tabWidget->height());
            }
            else {
                dragSize.setHeight(s + this->height());
                dragSize.setWidth(tabWidget->width());
            }
        }
    }
    ignoreMouse = false;
    QSize mwSize = getMainWindow()->size();
    dragSize.setWidth(std::max(OverlayParams::getDockOverlayMinimumSize(),
                               static_cast<long>(std::min(mwSize.width()/2, dragSize.width()))));
    dragSize.setHeight(std::max(OverlayParams::getDockOverlayMinimumSize(),
                               static_cast<long>(std::min(mwSize.height()/2, dragSize.height()))));

    dragOffset = me->pos();
    setCursor(Qt::ClosedHandCursor);
    mouseMovePending = true;
}

void OverlayTitleBar::mouseReleaseEvent(QMouseEvent *me)
{
    if (ignoreMouse) {
        me->ignore();
        return;
    }

    setCursor(Qt::OpenHandCursor);
    mouseMovePending = false;
    if (OverlayTabWidget::_Dragging != this)
        return;

    if (me->button() != Qt::LeftButton)
        return;

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    QPoint point = me->globalPos();
#else
    QPoint point = me->globalPosition().toPoint();
#endif

    OverlayTabWidget::_Dragging = nullptr;
    OverlayManager::instance()->dragDockWidget(point,
                                               parentWidget(),
                                               dragOffset,
                                               dragSize,
                                               true);
    if (OverlayTabWidget::_DragFrame)
        OverlayTabWidget::_DragFrame->hide();
    OverlayTabWidget::dropDragFloating();
}

void OverlayTitleBar::keyPressEvent(QKeyEvent *ke)
{
    if (OverlayTabWidget::_Dragging == this && ke->key() == Qt::Key_Escape)
        endDrag();
}


// -----------------------------------------------------------

OverlayDragFrame::OverlayDragFrame(QWidget * parent)
    :QWidget(parent)
{
}

void OverlayDragFrame::paintEvent(QPaintEvent *)
{
    QPainter painter(this);
    paintFrame(painter, rect(), accentColor(this));
}

QColor OverlayDragFrame::accentColor(const QWidget *widget)
{
    // A theme is a style sheet (MainWindow/StyleSheet), and its accent is
    // a parameter the sheet is filled in with (Application::
    // replaceVariablesInQss): nothing puts it into the palette. With no
    // sheet chosen the palette is all there is. Not qApp->styleSheet():
    // the application carries a sheet of its own in every session.
    if (!MainWindowParams::getStyleSheet().empty()) {
        const unsigned long packed = ThemeParams::getThemeAccentColor1();
        return QColor(int((packed >> 24) & 0xff), int((packed >> 16) & 0xff),
                      int((packed >> 8) & 0xff));
    }
    return (widget ? widget->palette() : qApp->palette()).color(QPalette::Highlight);
}

void OverlayDragFrame::paintFrame(QPainter &painter, const QRect &rect, const QColor &accent)
{
    if (rect.width() < 2 || rect.height() < 2)
        return;
    painter.save();
    painter.setRenderHint(QPainter::Antialiasing, false);
    QColor face = accent;
    face.setAlphaF(FaceOpacity);
    painter.fillRect(rect, face);
    painter.setBrush(Qt::NoBrush);
    if (rect.width() > 8 && rect.height() > 8) {
        QPen border(Qt::white, 2);
        border.setJoinStyle(Qt::MiterJoin);
        painter.setPen(border);
        painter.drawRect(rect.adjusted(2, 2, -2, -2));
    }
    painter.setPen(QPen(QColor(0, 0, 0, 200), 1));
    painter.drawRect(rect.adjusted(0, 0, -1, -1));
    painter.restore();
}

QSize OverlayDragFrame::sizeHint() const
{
    return size();
}

QSize OverlayDragFrame::minimumSizeHint() const
{
    return minimumSize();
}

// -----------------------------------------------------------

OverlaySizeGrip::OverlaySizeGrip(QWidget * parent, bool vertical)
    :QWidget(parent), vertical(vertical)
{
    if (vertical) {
        this->setFixedHeight(6);
        this->setMinimumWidth(widgetMinSize(this,true));
        this->setCursor(Qt::SizeVerCursor);
    }
    else {
        this->setFixedWidth(6);
        this->setMinimumHeight(widgetMinSize(this,true));
        this->setCursor(Qt::SizeHorCursor);
    }
    setMouseTracking(true);
}

void OverlaySizeGrip::paintEvent(QPaintEvent*)
{
    QPainter painter(this);
    painter.setPen(Qt::transparent);
    painter.setOpacity(0.5);
    painter.setBrush(QBrush(Qt::black, Qt::Dense6Pattern));
    QRect rect(this->rect());
    painter.drawRect(rect);
}

void OverlaySizeGrip::mouseMoveEvent(QMouseEvent *me)
{
#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    QPoint point = me->globalPos();
#else
    QPoint point = me->globalPosition().toPoint();
#endif

    if ((me->buttons() & Qt::LeftButton)) {
        Q_EMIT dragMove(point);
    }
}

void OverlaySizeGrip::mousePressEvent(QMouseEvent *)
{
}

void OverlaySizeGrip::mouseReleaseEvent(QMouseEvent *)
{
}

// -----------------------------------------------------------

OverlaySplitter::OverlaySplitter(QWidget *parent)
    : QSplitter(parent)
{
}

QSplitterHandle * OverlaySplitter::createHandle()
{
    auto widget = new OverlaySplitterHandle(this->orientation(), this);
    widget->setObjectName(QStringLiteral("OverlaySplitHandle"));
    QList<QAction*> actions;
    actions.append(&widget->actFloat);
    widget->setTitleItem(OverlayTabWidget::prepareTitleWidget(widget, actions));
    return widget;
}

// -----------------------------------------------------------

OverlaySplitterHandle::OverlaySplitterHandle(Qt::Orientation orientation, QSplitter *parent)
    : QSplitterHandle(orientation, parent)
{
    setMouseTracking(true);
    setFocusPolicy(Qt::ClickFocus);
    retranslate();
    refreshIcons();
    QObject::connect(&actFloat, &QAction::triggered, this, &OverlaySplitterHandle::onAction);
    timer.setSingleShot(true);
    QObject::connect(&timer, &QTimer::timeout, this, &OverlaySplitterHandle::onTimer);
}

void OverlaySplitterHandle::refreshIcons()
{
    actFloat.setIcon(BitmapFactory().pixmap("qss:overlay/float.svg"));
}

void OverlaySplitterHandle::onTimer()
{
    if (isVisible() && qApp->widgetAt(OverlayManager::pointerPos()) != this)
        showTitle(false);
}

void OverlaySplitterHandle::showEvent(QShowEvent *ev)
{
    if (OverlayParams::getDockOverlaySplitterHandleTimeout() > 0
            && qApp->widgetAt(OverlayManager::pointerPos()) != this)
        timer.start(OverlayParams::getDockOverlaySplitterHandleTimeout());
    QSplitterHandle::showEvent(ev);
}

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
void OverlaySplitterHandle::enterEvent(QEvent *ev)
#else
void OverlaySplitterHandle::enterEvent(QEnterEvent *ev)
#endif
{
    timer.stop();
    QSplitterHandle::enterEvent(ev);
}

void OverlaySplitterHandle::leaveEvent(QEvent *ev)
{
    if (OverlayParams::getDockOverlaySplitterHandleTimeout() > 0)
        timer.start(OverlayParams::getDockOverlaySplitterHandleTimeout());
    QSplitterHandle::leaveEvent(ev);
}

QSize OverlaySplitterHandle::sizeHint() const
{ 
    QSize size = QSplitterHandle::sizeHint();
    int minSize = widgetMinSize(this,true);
    if (this->orientation() == Qt::Vertical)
        size.setHeight(std::max(minSize, size.height()));
    else
        size.setWidth(std::max(minSize, size.width()));
    return size;
}

void OverlaySplitterHandle::onAction()
{
    auto action = qobject_cast<QAction*>(sender());
    if(action == &actFloat) {
        QDockWidget *dock = dockWidget();
        if (dock)
            OverlayManager::instance()->floatDockWidget(dock);
    }
}

QDockWidget *OverlaySplitterHandle::dockWidget()
{
    QSplitter *parent = splitter();
    if (!parent)
        return nullptr;

    if (parent->handle(this->idx) != this) {
        this->idx = -1;
        for (int i=0, c=parent->count(); i<c; ++i) {
            if (parent->handle(i) == this) {
                this->idx = i;
                break;
            }
        }
    }
    return qobject_cast<QDockWidget*>(parent->widget(this->idx));
}

void OverlaySplitterHandle::retranslate()
{
    actFloat.setToolTip(QObject::tr("Toggle floating window"));
}

void OverlaySplitterHandle::changeEvent(QEvent *e)
{
    QSplitterHandle::changeEvent(e);
    if (e->type() == QEvent::LanguageChange)
        retranslate();
}

void OverlaySplitterHandle::setTitleItem(QLayoutItem *item)
{
    titleItem = item;
}

void OverlaySplitterHandle::showTitle(bool enable)
{
    if (_showTitle == enable)
        return;
    if (!enable)
        unsetCursor();
    else {
        setCursor(this->orientation() == Qt::Horizontal
                ?  Qt::SizeHorCursor : Qt::SizeVerCursor);
        if (OverlayParams::getDockOverlaySplitterHandleTimeout() > 0
                && qApp->widgetAt(OverlayManager::pointerPos()) != this)
            timer.start(OverlayParams::getDockOverlaySplitterHandleTimeout());
    }
    _showTitle = enable;
    for (auto child : findChildren<QWidget*>(QString(), Qt::FindDirectChildrenOnly))
        child->setVisible(enable);
    update();
}

void OverlaySplitterHandle::paintEvent(QPaintEvent *e)
{
    if (!_showTitle)
        return;

    if (!titleItem) {
        QSplitterHandle::paintEvent(e);
        return;
    }

    int flags = Qt::AlignCenter;
    auto tabWidget = qobject_cast<OverlayTabWidget*>(
            splitter() ? splitter()->parentWidget() : nullptr);

    if (tabWidget) {
        switch(tabWidget->getDockArea()) {
        case Qt::TopDockWidgetArea:
        case Qt::RightDockWidgetArea:
            flags = Qt::AlignRight;
            break;
        case Qt::BottomDockWidgetArea:
        case Qt::LeftDockWidgetArea:
            flags = Qt::AlignLeft;
            break;
        default:
            break;
        }
    }

    QDockWidget *dock = dockWidget();
    if (!dock) {
        QSplitterHandle::paintEvent(e);
        return;
    }
    
    QPainter painter(this);
    painter.fillRect(this->rect(), painter.background());

    QRect r = titleItem->geometry();
    if (this->orientation() != Qt::Vertical) {
        r = r.transposed();
        painter.translate(r.left(), r.top() + r.width());
        painter.rotate(-90);
        painter.translate(-r.left(), -r.top());
    }
    QString text = painter.fontMetrics().elidedText(
            dock->windowTitle(), Qt::ElideRight, r.width());

    painter.drawText(r, flags, text);
}

void OverlaySplitterHandle::endDrag()
{
    auto tabWidget = qobject_cast<OverlayTabWidget*>(splitter()->parentWidget());
    if (tabWidget) {
        dockWidget();
        tabWidget->onSplitterResize(this->idx);
    }
    OverlayTabWidget::_Dragging = nullptr;
    setCursor(this->orientation() == Qt::Horizontal
            ?  Qt::SizeHorCursor : Qt::SizeVerCursor);
    if (OverlayTabWidget::_DragFrame)
        OverlayTabWidget::_DragFrame->hide();
    OverlayTabWidget::dropDragFloating();
}

void OverlaySplitterHandle::keyPressEvent(QKeyEvent *ke)
{
    if (OverlayTabWidget::_Dragging == this && ke->key() == Qt::Key_Escape)
        endDrag();
}

void OverlaySplitterHandle::mouseMoveEvent(QMouseEvent *me)
{
    if (OverlayTabWidget::_Dragging != this)
        return;

    if (!(me->buttons() & Qt::LeftButton)) {
        endDrag();
        return;
    }

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    QPoint point = me->globalPos();
#else
    QPoint point = me->globalPosition().toPoint();
#endif

    if (dragging == 1) {
        OverlayTabWidget *overlay = qobject_cast<OverlayTabWidget*>(
                splitter()->parentWidget());
        QPoint pos = me->pos();
        if (overlay) {
            switch(overlay->getDockArea()) {
            case Qt::LeftDockWidgetArea:
            case Qt::RightDockWidgetArea:
                if (pos.x() < 0 || pos.x() > overlay->width())
                    dragging = 2;
                break;
            case Qt::TopDockWidgetArea:
            case Qt::BottomDockWidgetArea:
                if (pos.y() < 0 || pos.y() > overlay->height())
                    dragging = 2;
                break;
            default:
                break;
            }
        }
        if (dragging == 1) {
            QPoint offset = parentWidget()->mapFromGlobal(point) - dragOffset;
            moveSplitter(this->orientation() == Qt::Horizontal ? offset.x() : offset.y());
            return;
        }
        setCursor(Qt::ClosedHandCursor);
    }

    OverlayManager::instance()->dragDockWidget(point,
                                               dockWidget(),
                                               dragOffset,
                                               dragSize);
}

void OverlaySplitterHandle::mousePressEvent(QMouseEvent *me)
{
    if (OverlayTabWidget::_Dragging || !getMainWindow() || me->button() != Qt::LeftButton)
        return;

    OverlayTabWidget::_Dragging = this;
    dragging = 1;
    dragOffset = me->pos();
    auto dock = dockWidget();
    if (dock) {
        dragSize = dock->size();
        dock->show();
    } else
        dragSize = QSize();

    QSize mwSize = getMainWindow()->size();
    dragSize.setWidth(std::max(OverlayParams::getDockOverlayMinimumSize(),
                               static_cast<long>(std::min(mwSize.width()/2, dragSize.width()))));
    dragSize.setHeight(std::max(OverlayParams::getDockOverlayMinimumSize(),
                                static_cast<long>(std::min(mwSize.height()/2, dragSize.height()))));

}

void OverlaySplitterHandle::mouseReleaseEvent(QMouseEvent *me)
{
    if (OverlayTabWidget::_Dragging != this || me->button() != Qt::LeftButton) 
        return;

    if (dragging == 1) {
        endDrag();
        return;
    }
    endDrag();

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    QPoint point = me->globalPos();
#else
    QPoint point = me->globalPosition().toPoint();
#endif

    OverlayManager::instance()->dragDockWidget(point,
                                               dockWidget(),
                                               dragOffset,
                                               dragSize,
                                               true);
    // Warning! the handle itself maybe deleted after return from
    // dragDockWidget().
}

// -----------------------------------------------------------

OverlayGraphicsEffect::OverlayGraphicsEffect(QObject *parent) :
    QGraphicsEffect(parent),
    _enabled(false),
    _size(1,1),
    _blurRadius(2.0f),
    _color(0, 0, 0, 80)
{
}

QT_BEGIN_NAMESPACE
  extern Q_WIDGETS_EXPORT void qt_blurImage(QPainter *p, QImage &blurImage, qreal radius, bool quality, bool alphaOnly, int transposed = 0 );
QT_END_NAMESPACE

void OverlayGraphicsEffect::draw(QPainter* painter)
{
    // if nothing to show outside the item, just draw source
    if (!_enabled || _blurRadius + _size.height() <= 0 || _blurRadius + _size.width() <= 0) {
        drawSource(painter);
        return;
    }

    PixmapPadMode mode = QGraphicsEffect::PadToEffectiveBoundingRect;
    QPoint offset;
    QPixmap px = sourcePixmap(Qt::DeviceCoordinates, &offset, mode);

    // return if no source
    if (px.isNull())
        return;

#if 0
    if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
        static int count;
        getMainWindow()->showMessage(
                QStringLiteral("dock overlay redraw %1").arg(count++));
    }
#endif

    QTransform restoreTransform = painter->worldTransform();
    painter->setWorldTransform(QTransform());

    // What is outlined: text, icons, whatever is painted to be read over the
    // 3D view -- not the see-through backgrounds an overlaid panel keeps
    // behind its items (docs/HandsOnQueue.md entries 69 and 87). Outlined
    // with the rest, such a background had the outline's dark laid under the
    // whole of it and a rim around it: (124,124,124) at 150 came to the
    // screen as (98,98,98) at 232 in a frame of (50,50,50). So only what is
    // more opaque than those backgrounds are makes the outline.
    const QImage source = px.toImage().convertToFormat(QImage::Format_ARGB32_Premultiplied);
    QImage ink = source;
    const int limit = std::min(OverlayManager::overlayAlpha() + 8, 250);
    for (int y = 0; y < ink.height(); ++y) {
        auto line = reinterpret_cast<QRgb*>(ink.scanLine(y));
        for (int x = 0, width = ink.width(); x < width; ++x) {
            if (qAlpha(line[x]) <= limit)
                line[x] = 0;
        }
    }

    // Calculate size for the background image
    QImage tmp(px.size(), QImage::Format_ARGB32_Premultiplied);
    tmp.setDevicePixelRatio(px.devicePixelRatioF());
    tmp.fill(0);
    QPainter tmpPainter(&tmp);
    QPainterPath clip;
    tmpPainter.setCompositionMode(QPainter::CompositionMode_Source);
    if(_size.width() == 0 && _size.height() == 0)
        tmpPainter.drawImage(QPoint(0, 0), ink);
    else {
        // exclude splitter handles
        auto splitter = qobject_cast<QSplitter*>(parent());
        if (splitter) {
            int i = -1;
            for (int size : splitter->sizes()) {
                ++i;
                if (!size)
                    continue;
                QWidget *w = splitter->widget(i);
                if (w->findChild<TaskView::TaskView*>())
                    continue;
                QRect rect = w->geometry();
                if (splitter->orientation() == Qt::Vertical)
                    clip.addRect(rect.x(), rect.y()+4,
                                rect.width(), rect.height()-4);
                else
                    clip.addRect(rect.x()+4, rect.y(),
                                rect.width()-4, rect.height());
            }
            if (clip.isEmpty()) {
                drawSource(painter);
                return;
            }
            tmpPainter.setClipPath(clip);
        }

        for (int x=-_size.width();x<=_size.width();++x) {
            for (int y=-_size.height();y<=_size.height();++y) {
                if (x || y) {
                    tmpPainter.drawImage(QPoint(x, y), ink);
                    tmpPainter.setCompositionMode(QPainter::CompositionMode_SourceOver);
                }
            }
        }
    }
    tmpPainter.end();

    // blur the alpha channel
    QImage blurred(tmp.size(), QImage::Format_ARGB32_Premultiplied);
    blurred.setDevicePixelRatio(px.devicePixelRatioF());
    blurred.fill(0);
    QPainter blurPainter(&blurred);
    qt_blurImage(&blurPainter, tmp, blurRadius(), false, true);
    blurPainter.end();

    tmp = blurred;

    // blacken the image...
    tmpPainter.begin(&tmp);
    tmpPainter.setCompositionMode(QPainter::CompositionMode_SourceIn);
    tmpPainter.fillRect(tmp.rect(), color());
    tmpPainter.end();

    // Where what is drawn stands on a ground of its own -- a tree item with
    // its background, a line of the console with its, a button -- the outline
    // is not laid under the ground: there it darkened the whole of the ground
    // and edged its rim (docs/HandsOnQueue.md entries 87 and 98). It is laid
    // OVER the ground and under the letters, so that it edges the letters
    // alone -- a text's colour is not always one that reads on the ground it
    // is given (entry 98, asked 2026-10-14; it comes and goes with the
    // outline itself, there is no setting of its own). Letters are told from
    // their ground by opacity: a ground is at the overlay's, ink above it.
    // Each part of the outline goes where it is drawn: `tmp` keeps what lies
    // over the 3D view, `over` takes what lies over a ground, and what would
    // lie on ink is dropped.
    QImage over(tmp.size(), QImage::Format_ARGB32_Premultiplied);
    over.setDevicePixelRatio(px.devicePixelRatioF());
    over.fill(0);
    {
        const int ground = std::max(OverlayManager::overlayAlpha() - 3, 1);
        const QPoint shift(qRound(_offset.x()), qRound(_offset.y()));
        for (int y = 0; y < tmp.height(); ++y) {
            const int sy = y + shift.y();
            if (sy < 0 || sy >= source.height())
                continue;
            auto line = reinterpret_cast<QRgb*>(tmp.scanLine(y));
            auto above = reinterpret_cast<QRgb*>(over.scanLine(y));
            auto under = reinterpret_cast<const QRgb*>(source.constScanLine(sy));
            for (int x = 0, width = tmp.width(); x < width; ++x) {
                const int sx = x + shift.x();
                if (sx < 0 || sx >= source.width())
                    continue;
                const int alpha = qAlpha(under[sx]);
                if (alpha < ground)
                    continue;
                if (alpha <= limit)
                    above[x] = line[x];
                line[x] = 0;
            }
        }
    }

    // draw the blurred shadow...
    painter->drawImage(QPointF(offset.x()+_offset.x(), offset.y()+_offset.y()), tmp);

    // draw the actual pixmap...
    painter->drawPixmap(offset, px, QRectF());

    // ... and the part of the shadow that lies on a ground, over the ground
    painter->drawImage(QPointF(offset.x()+_offset.x(), offset.y()+_offset.y()), over);

#if 0
    QWidget *focus = qApp->focusWidget();
    if (focus) {
        QWidget *widget = qobject_cast<QWidget*>(this->parent());
        if (auto *edit = qobject_cast<QPlainTextEdit*>(focus)) {
            if (!edit->isReadOnly() && edit->isEnabled()) {
                for(auto w=edit->parentWidget(); w; w=w->parentWidget()) {
                    if (w == widget) {
                        QRect r = edit->cursorRect();
                        QRect rect(edit->viewport()->mapTo(widget, r.topLeft()), 
                                edit->viewport()->mapTo(widget, r.bottomRight()));
                        // painter->fillRect(rect, edit->textColor());
                        // painter->fillRect(rect, edit->currentCharFormat().foreground());
                        painter->fillRect(rect.translated(offset), Qt::white);
                    }
                }
            }
        }
    }
#endif

    // restore world transform
    painter->setWorldTransform(restoreTransform);
}

QRectF OverlayGraphicsEffect::boundingRectFor(const QRectF& rect) const
{
    if (!_enabled)
        return rect;
    return rect.united(rect.adjusted(-_blurRadius - _size.width() + _offset.x(), 
                                     -_blurRadius - _size.height()+ _offset.y(), 
                                     _blurRadius + _size.width() + _offset.x(),
                                     _blurRadius + _size.height() + _offset.y()));
}

#include "moc_OverlayWidgets.cpp"
