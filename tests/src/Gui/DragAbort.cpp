/***************************************************************************
 *   Copyright (c) 2026 FreeCAD contributors                               *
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

/// The rules of Gui::DragAbort (docs/DragAbort.md) on a synthetic drag:
/// a widget that counts what reaches it, events sent to it and to another
/// widget (the one with the focus, say), under the offscreen platform.

#include <FCConfig.h>

#include <gtest/gtest.h>

#include <array>
#include <memory>

#include <QAction>
#include <QApplication>
#include <QContextMenuEvent>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QShortcut>
#include <QWheelEvent>
#include <QWidget>

#include <Gui/DragAbort.h>

using Gui::DragAbort;

namespace
{

QApplication* app = nullptr;

//! counts the events that reach it
class Counter: public QWidget
{
public:
    int presses = 0;
    int releases = 0;
    int moves = 0;
    int wheels = 0;
    int menus = 0;
    int keys = 0;

protected:
    void mousePressEvent(QMouseEvent*) override
    {
        ++presses;
    }
    void mouseReleaseEvent(QMouseEvent*) override
    {
        ++releases;
    }
    void mouseMoveEvent(QMouseEvent*) override
    {
        ++moves;
    }
    void wheelEvent(QWheelEvent*) override
    {
        ++wheels;
    }
    void contextMenuEvent(QContextMenuEvent*) override
    {
        ++menus;
    }
    void keyPressEvent(QKeyEvent*) override
    {
        ++keys;
    }
    void keyReleaseEvent(QKeyEvent*) override
    {
        ++keys;
    }
};

class DragAbortTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        qputenv("QT_QPA_PLATFORM", "offscreen");
        static int qargc = 1;
        static std::array<char, 32> qexe {"DragAbort_tests_run"};
        static std::array<char*, 2> qargv {qexe.data(), nullptr};
        app = new QApplication(qargc, qargv.data());
    }

    void SetUp() override
    {
        view = std::make_unique<Counter>();
        other = std::make_unique<Counter>();
        aborts = 0;
    }

    void TearDown() override
    {
        QCoreApplication::processEvents();
        other.reset();
        view.reset();
    }

    //! a drag with the left button begun on the view
    DragAbort::Token beginDrag(bool otherButtonsAbort = true, QObject* owner = nullptr)
    {
        press(view.get(), Qt::LeftButton, Qt::LeftButton);
        return DragAbort::begin({Qt::LeftButton,
                                 otherButtonsAbort,
                                 [this] {
                                     ++aborts;
                                 },
                                 "test",
                                 owner});
    }

    static void press(QWidget* w, Qt::MouseButton button, Qt::MouseButtons buttons)
    {
        QMouseEvent ev(QEvent::MouseButtonPress,
                       QPointF(5, 5),
                       QPointF(5, 5),
                       button,
                       buttons,
                       Qt::NoModifier);
        QApplication::sendEvent(w, &ev);
    }
    static void release(QWidget* w, Qt::MouseButton button, Qt::MouseButtons buttons)
    {
        QMouseEvent ev(QEvent::MouseButtonRelease,
                       QPointF(5, 5),
                       QPointF(5, 5),
                       button,
                       buttons,
                       Qt::NoModifier);
        QApplication::sendEvent(w, &ev);
    }
    static void move(QWidget* w, Qt::MouseButtons buttons)
    {
        QMouseEvent ev(QEvent::MouseMove,
                       QPointF(9, 9),
                       QPointF(9, 9),
                       Qt::NoButton,
                       buttons,
                       Qt::NoModifier);
        QApplication::sendEvent(w, &ev);
    }
    static void wheel(QWidget* w)
    {
        QWheelEvent ev(QPointF(5, 5),
                       QPointF(5, 5),
                       QPoint(),
                       QPoint(0, 120),
                       Qt::LeftButton,
                       Qt::NoModifier,
                       Qt::NoScrollPhase,
                       false);
        QApplication::sendEvent(w, &ev);
    }
    static void menu(QWidget* w)
    {
        QContextMenuEvent ev(QContextMenuEvent::Mouse, QPoint(5, 5), QPoint(5, 5));
        QApplication::sendEvent(w, &ev);
    }
    //! the shortcut override, then the key press: as the shortcut map sends
    //! them. Answers whether the override was taken.
    static bool esc(QWidget* w, bool autoRepeat = false)
    {
        QKeyEvent over(QEvent::ShortcutOverride, Qt::Key_Escape, Qt::NoModifier);
        over.ignore();
        QApplication::sendEvent(w, &over);
        QKeyEvent ev(QEvent::KeyPress, Qt::Key_Escape, Qt::NoModifier, QString(), autoRepeat);
        QApplication::sendEvent(w, &ev);
        QKeyEvent up(QEvent::KeyRelease, Qt::Key_Escape, Qt::NoModifier, QString(), autoRepeat);
        QApplication::sendEvent(w, &up);
        return over.isAccepted();
    }

    std::unique_ptr<Counter> view;
    std::unique_ptr<Counter> other;
    int aborts = 0;
};

}  // namespace

TEST_F(DragAbortTest, nothingWatchesWithoutADrag)
{
    EXPECT_FALSE(DragAbort::watching());
    EXPECT_FALSE(DragAbort::dragging());
    EXPECT_FALSE(esc(other.get()));
    EXPECT_EQ(other->keys, 2);  // Esc is Esc
    press(view.get(), Qt::RightButton, Qt::RightButton);
    EXPECT_EQ(view->presses, 1);
}

TEST_F(DragAbortTest, aNormalEndCommitsAndLeavesNothing)
{
    auto token = beginDrag();
    EXPECT_TRUE(DragAbort::dragging());
    EXPECT_TRUE(DragAbort::watching());
    move(view.get(), Qt::LeftButton);
    release(view.get(), Qt::LeftButton, Qt::NoButton);
    EXPECT_EQ(view->moves, 1);  // the drag's own events pass
    EXPECT_EQ(view->releases, 1);
    DragAbort::end(token);
    EXPECT_FALSE(DragAbort::watching());
    EXPECT_EQ(aborts, 0);
    DragAbort::end(token);  // idempotent
    EXPECT_FALSE(DragAbort::watching());
}

TEST_F(DragAbortTest, escAbortsForAnyReceiverAndTakesTheRest)
{
    auto token = beginDrag();
    // Esc goes where the focus is, not to the view
    EXPECT_TRUE(esc(other.get())) << "the shortcut override taken: no Esc shortcut fires";
    EXPECT_EQ(aborts, 1);
    EXPECT_EQ(other->keys, 0) << "Esc does nothing else";
    EXPECT_FALSE(DragAbort::dragging());
    DragAbort::end(token);  // from the owner's abort path: harmless
    // the rest of the gesture, anywhere, is taken
    EXPECT_TRUE(esc(other.get(), true));
    move(view.get(), Qt::LeftButton);
    wheel(view.get());
    press(view.get(), Qt::RightButton, Qt::LeftButton | Qt::RightButton);
    menu(view.get());
    release(view.get(), Qt::RightButton, Qt::LeftButton);
    EXPECT_EQ(aborts, 1) << "aborted once";
    EXPECT_TRUE(DragAbort::watching()) << "the left button is still held";
    release(view.get(), Qt::LeftButton, Qt::NoButton);
    // the context menu Windows shows with the last release
    menu(view.get());
    EXPECT_EQ(view->moves + view->wheels + view->presses - 1 + view->menus + view->releases, 0)
        << view->moves << " " << view->wheels << " " << view->presses << " " << view->menus << " "
        << view->releases;
    QCoreApplication::processEvents();
    EXPECT_FALSE(DragAbort::watching()) << "gone once the gesture is over";
    // the next Esc and click mean what they always meant
    EXPECT_FALSE(esc(other.get()));
    EXPECT_EQ(other->keys, 2);
    press(view.get(), Qt::RightButton, Qt::RightButton);
    EXPECT_EQ(view->presses, 2);
}

TEST_F(DragAbortTest, anotherButtonAborts)
{
    for (Qt::MouseButton button : {Qt::RightButton, Qt::MiddleButton}) {
        aborts = 0;
        const int before = view->presses;
        beginDrag();
        press(view.get(), button, Qt::LeftButton | button);
        EXPECT_EQ(aborts, 1) << int(button);
        EXPECT_EQ(view->presses, before + 1) << "the aborting press does nothing else";
        menu(view.get());  // a context menu on the press (macOS, Linux)
        EXPECT_EQ(view->menus, 0);
        release(view.get(), button, Qt::LeftButton);
        release(view.get(), Qt::LeftButton, Qt::NoButton);
        EXPECT_EQ(view->releases, 0);
        QCoreApplication::processEvents();
        EXPECT_FALSE(DragAbort::watching());
    }
}

TEST_F(DragAbortTest, onlyEscWhereOtherButtonsArePartOfTheGesture)
{
    auto token = beginDrag(false);
    press(view.get(), Qt::RightButton, Qt::LeftButton | Qt::RightButton);
    EXPECT_EQ(aborts, 0);
    EXPECT_EQ(view->presses, 2);
    EXPECT_TRUE(esc(other.get()));
    EXPECT_EQ(aborts, 1);
    release(view.get(), Qt::RightButton, Qt::LeftButton);
    release(view.get(), Qt::LeftButton, Qt::NoButton);
    QCoreApplication::processEvents();
    EXPECT_FALSE(DragAbort::watching());
    DragAbort::end(token);
}

TEST_F(DragAbortTest, anOwnerGoneTakesItsDragWithIt)
{
    auto owner = std::make_unique<QObject>();
    beginDrag(true, owner.get());
    EXPECT_TRUE(DragAbort::watching());
    owner.reset();
    EXPECT_FALSE(DragAbort::watching()) << "no filter left behind";
    EXPECT_FALSE(esc(other.get()));
    EXPECT_EQ(aborts, 0) << "no callback into what is gone";
}

TEST_F(DragAbortTest, aSecondDragPutsTheFirstBack)
{
    auto first = beginDrag();
    int second = 0;
    auto token = DragAbort::begin({Qt::LeftButton,
                                   true,
                                   [&second] {
                                       ++second;
                                   },
                                   "second",
                                   {}});
    EXPECT_EQ(aborts, 1);
    EXPECT_TRUE(DragAbort::dragging());
    DragAbort::end(first);  // no-op: not the registered drag
    EXPECT_TRUE(DragAbort::dragging());
    DragAbort::end(token);
    EXPECT_FALSE(DragAbort::watching());
    EXPECT_EQ(second, 0);
}

namespace
{
//! an application filter that takes every Esc key press it is shown, as an
//! application-wide Esc does (the abort question of a recompute with the
//! workers, the notice of an Esc that ends no edit)
//! Stands for the window (QWidgetWindow) a mouse event passes through before
//! it reaches a widget
class WindowCounter: public QObject
{
public:
    int mouse = 0;

protected:
    bool event(QEvent* e) override
    {
        switch (e->type()) {
            case QEvent::MouseButtonPress:
            case QEvent::MouseButtonRelease:
            case QEvent::MouseMove:
            case QEvent::Wheel:
                ++mouse;
                return true;
            default:
                return QObject::event(e);
        }
    }
};

// The window keeps Qt's record of the gesture (the widget that took the
// press, the implicit grab): taken there, it outlived an aborted drag and the
// next context menu went to the dragged widget. Only a widget's delivery is
// judged and taken.
TEST_F(DragAbortTest, theWindowsEventsPassItsWidgetsAreTaken)
{
    WindowCounter window;
    auto send = [&window](QEvent::Type type, Qt::MouseButton button, Qt::MouseButtons buttons) {
        QMouseEvent ev(type, QPointF(5, 5), QPointF(5, 5), button, buttons, Qt::NoModifier);
        QApplication::sendEvent(&window, &ev);
    };
    beginDrag();
    send(QEvent::MouseButtonPress, Qt::RightButton, Qt::LeftButton | Qt::RightButton);
    EXPECT_EQ(window.mouse, 1) << "the window sees the press";
    EXPECT_EQ(aborts, 0) << "the press aborts on its way to the widget, not at the window";
    press(view.get(), Qt::RightButton, Qt::LeftButton | Qt::RightButton);
    EXPECT_EQ(aborts, 1);
    send(QEvent::MouseMove, Qt::NoButton, Qt::LeftButton | Qt::RightButton);
    send(QEvent::MouseButtonRelease, Qt::RightButton, Qt::LeftButton);
    send(QEvent::MouseButtonRelease, Qt::LeftButton, Qt::NoButton);
    EXPECT_EQ(window.mouse, 4) << "the rest of the gesture passes the window";
    EXPECT_TRUE(DragAbort::watching()) << "the window's release does not end the taking";
    release(view.get(), Qt::RightButton, Qt::LeftButton);
    release(view.get(), Qt::LeftButton, Qt::NoButton);
    EXPECT_EQ(view->releases, 0) << "the widget's are taken";
    QCoreApplication::processEvents();
    EXPECT_FALSE(DragAbort::watching());
}

class EscTaker: public QObject
{
public:
    int taken = 0;
    bool eventFilter(QObject*, QEvent* e) override
    {
        if (e->type() == QEvent::KeyPress && static_cast<QKeyEvent*>(e)->key() == Qt::Key_Escape) {
            ++taken;
            return true;
        }
        return false;
    }
};
}  // namespace

TEST_F(DragAbortTest, aDragsEscGoesFirstBeforeAFilterInstalledDuringIt)
{
    EscTaker before;
    EscTaker during;
    qApp->installEventFilter(&before);
    auto token = beginDrag();
    // installed after begin(): asked first, as the last installed is
    qApp->installEventFilter(&during);
    esc(other.get());
    EXPECT_EQ(aborts, 1) << "the drag's Esc";
    EXPECT_EQ(during.taken, 0) << "a filter installed during the drag never saw it";
    EXPECT_EQ(before.taken, 0) << "nor one installed before";
    release(view.get(), Qt::LeftButton, Qt::NoButton);
    QCoreApplication::processEvents();
    DragAbort::end(token);
    EXPECT_FALSE(DragAbort::watching());
    // no drag: Esc is theirs again
    esc(other.get());
    EXPECT_EQ(during.taken, 1);
    qApp->removeEventFilter(&during);
    qApp->removeEventFilter(&before);
}
