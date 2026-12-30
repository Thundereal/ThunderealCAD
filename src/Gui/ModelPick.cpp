// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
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

#include <map>
#include <memory>

#include <QAbstractSpinBox>
#include <QApplication>
#include <QCoreApplication>
#include <QKeyEvent>
#include <QLineEdit>
#include <QPainter>
#include <QPlainTextEdit>
#include <QPointer>
#include <QTextEdit>
#include <QTimer>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>

#include "Action.h"
#include "Application.h"
#include "BitmapFactory.h"
#include "Command.h"
#include "Document.h"
#include "InputHint.h"
#include "MainWindow.h"
#include "MDIView.h"
#include "ModelPick.h"
#include "SceneControl.h"
#include "Selection.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"
#include "ViewWorkbench.h"

using namespace Gui;

namespace
{

struct Picked
{
    std::string doc, obj, sub;
};

/// Lets through what the step takes, for the highlight as for the pick
class Gate: public SelectionGate
{
public:
    /// \a only: the document it is to be in, none for any
    Gate(std::function<bool(App::DocumentObject*)> takes, std::string only)
        : takes(std::move(takes))
        , only(std::move(only))
    {}

    bool allow(App::Document*, App::DocumentObject* obj, const char*) override
    {
        if (!obj || !obj->isAttachedToDocument()) {
            return false;
        }
        const std::string docName = obj->getDocument()->getName();
        if (!only.empty() && docName != only) {
            notAllowedReason = QT_TR_NOOP("This tool cannot use an object of another document");
            return false;
        }
        // Asked for with every move of the mouse, and the answer may need the shape
        const std::pair key {docName, obj->getID()};
        auto it = known.find(key);
        if (it == known.end()) {
            it = known.emplace(key, takes(obj)).first;
        }
        if (!it->second) {
            notAllowedReason = QT_TR_NOOP("This tool cannot use this object");
        }
        return it->second;
    }

private:
    std::function<bool(App::DocumentObject*)> takes;
    std::string only;
    std::map<std::pair<std::string, long>, bool> known;
};

/// A cross with the command's icon beside it
QCursor cursorFor(const Command& cmd)
{
    constexpr int size = 40;
    constexpr int cross = 8;
    constexpr int icon = 24;
    const qreal ratio = getMainWindow()->devicePixelRatioF();
    QPixmap picture(QSize(size, size) * ratio);
    picture.setDevicePixelRatio(ratio);
    picture.fill(Qt::transparent);
    {
        QPainter painter(&picture);
        const auto colour = QColor::fromRgb(QRgb(ViewParams::getCursorCrosshairColor() >> 8U));
        const auto edge = colour.lightness() > 127 ? QColor(Qt::black) : QColor(Qt::white);
        // Seen on any background: a thin line in a wider one
        for (const auto& [pen, width] : {std::pair {edge, 3.0}, std::pair {colour, 1.0}}) {
            painter.setPen(QPen(pen, width));
            painter.drawLine(QPointF(cross, 0.5), QPointF(cross, 2 * cross - 0.5));
            painter.drawLine(QPointF(0.5, cross), QPointF(2 * cross - 0.5, cross));
        }
        if (cmd.getPixmap()) {
            painter.drawPixmap(size - icon, size - icon, icon, icon,
                               BitmapFactory().iconFromTheme(cmd.getPixmap()).pixmap(icon, icon));
        }
    }
    return QCursor(picture, cross, cross);
}

class Picker: public QObject, public SelectionObserver
{
public:
    static Picker& instance()
    {
        // as long as the program: it is a filter of the application's
        static auto* picker = new Picker;  // NOLINT
        return *picker;
    }

    bool isRunning() const
    {
        return !command.empty();
    }

    bool isOf(const Command& cmd) const
    {
        return isRunning() && command == cmd.getName();
    }

    void start(Command& cmd, std::vector<ModelPick::Step> todo,
               const std::vector<App::DocumentObject*>& with)
    {
        stop();
        command = cmd.getName();
        menuText = QCoreApplication::translate(cmd.className(), cmd.getMenuText());
        menuText.remove(QLatin1Char('&'));
        steps = std::move(todo);
        hold = std::make_unique<ViewWorkbench::Hold>();
        document = App::GetApplication().getActiveDocument()
            ? App::GetApplication().getActiveDocument()->getName()
            : "";
        picked = selected();
        for (auto obj : with) {
            if (obj && obj->isAttachedToDocument()) {
                picked.push_back({obj->getDocument()->getName(), obj->getNameInDocument(), ""});
            }
        }
        cursor = cursorFor(cmd);
        if (auto action = cmd.getAction();
            action && (!action->action()->isCheckable() || action == releasing)) {
            pressed = action;
            action->setCheckable(true);
            action->setChecked(true, true);
        }
        activated = Application::Instance->signalActivateView.connect([this](const MDIView* view) {
            if (auto inventor = dynamic_cast<const View3DInventor*>(view)) {
                inventor->getViewer()->setToolCursor(cursor);
            }
        });
        closing = Application::Instance->signalDeleteDocument.connect([this](const Gui::Document&) {
            stop();
        });
        for (auto viewer : viewers()) {
            viewer->setToolCursor(cursor);
        }
        qApp->installEventFilter(this);
        ask();
        attachSelection();
    }

    void stop()
    {
        if (!isRunning()) {
            return;
        }
        command.clear();
        reminder.stop();
        steps.clear();
        picked.clear();
        taken = false;
        ++turn;
        qApp->removeEventFilter(this);
        detachSelection();
        activated.disconnect();
        closing.disconnect();
        if (gate) {
            Selection().rmvSelectionGate();
            gate = false;
        }
        for (auto viewer : viewers()) {
            viewer->unsetToolCursor();
        }
        if (pressed) {
            // No button that can stay pressed any more, but not at once: this may be its
            // own click, which reports itself as a toggle first and as a trigger after.
            // With the trigger back in its place by then it would start all over
            pressed->setChecked(false, true);
            releasing = pressed;
            pressed.clear();
            QTimer::singleShot(0, this, [this, action = releasing]() {
                if (action && action != pressed) {
                    action->setCheckable(false);
                }
                if (action == releasing) {
                    releasing.clear();
                }
            });
        }
        if (getMainWindow()) {
            getMainWindow()->showMessage(QString());
            getMainWindow()->hideHints();
        }
        hold.reset();
    }

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::MouseButtonPress
            || event->type() == QEvent::MouseButtonRelease) {
            modifiers = static_cast<QMouseEvent*>(event)->modifiers();
        }
        const bool asked = event->type() == QEvent::ShortcutOverride;
        if (!isRunning() || (event->type() != QEvent::KeyPress && !asked)
            || QApplication::activePopupWidget() || QApplication::activeModalWidget()) {
            return QObject::eventFilter(watched, event);
        }
        modifiers = static_cast<QKeyEvent*>(event)->modifiers();
        const int key = static_cast<QKeyEvent*>(event)->key();
        const bool ends = (key == Qt::Key_Return || key == Qt::Key_Enter) && !isTyping()
            && !selected().empty();
        if (key != Qt::Key_Escape && !ends) {
            return QObject::eventFilter(watched, event);
        }
        if (asked) {
            event->accept();    // a key for here, and no command's shortcut
            return true;
        }
        if (ends) {
            finishStep();
        }
        else {
            stop();
        }
        return true;
    }

    void onSelectionChanged(const SelectionChanges& msg) override
    {
        if (!isRunning() || taken
            || (msg.Type != SelectionChanges::AddSelection
                && msg.Type != SelectionChanges::SetSelection)) {
            return;
        }
        if (steps.front().several && modifiers.testFlag(Qt::ControlModifier)) {
            return;    // one more: Enter ends them
        }
        // Once the input that made it is done with
        taken = true;
        QTimer::singleShot(0, this, [this, now = turn]() {
            if (now == turn && isRunning()) {
                taken = false;
                finishStep();
            }
        });
    }

private:
    Picker()
        : SelectionObserver(false, ResolveMode::NoResolve)
    {
        // What is under the mouse, and why it is not taken, are told in the same place, for
        // a while. What to do comes back after it
        connect(&reminder, &QTimer::timeout, this, [this]() {
            if (getMainWindow() && getMainWindow()->shownMessage().isEmpty()) {
                getMainWindow()->showMessage(text, -1);
            }
        });
    }

    static std::vector<Picked> selected()
    {
        std::vector<Picked> all;
        for (const auto& sel : Selection().getCompleteSelection(ResolveMode::NoResolve)) {
            all.push_back({sel.DocName ? sel.DocName : "", sel.FeatName ? sel.FeatName : "",
                           sel.SubName ? sel.SubName : ""});
        }
        return all;
    }

    static std::vector<View3DInventorViewer*> viewers()
    {
        std::vector<View3DInventorViewer*> all;
        for (auto doc : App::GetApplication().getDocuments()) {
            auto gdoc = Application::Instance->getDocument(doc);
            if (!gdoc) {
                continue;
            }
            for (auto view : gdoc->getMDIViewsOfType(View3DInventor::getClassTypeId())) {
                if (auto inventor = dynamic_cast<View3DInventor*>(view)) {
                    all.push_back(inventor->getViewer());
                }
            }
        }
        return all;
    }

    /// A key typed into a field is the field's
    static bool isTyping()
    {
        auto widget = QApplication::focusWidget();
        return qobject_cast<QLineEdit*>(widget) || qobject_cast<QAbstractSpinBox*>(widget)
            || qobject_cast<QTextEdit*>(widget) || qobject_cast<QPlainTextEdit*>(widget);
    }

    /// Sets the present step up: a selection of its own, for only what it takes
    void ask()
    {
        const auto& step = steps.front();
        modifiers = Qt::NoModifier;
        Selection().rmvPreselect();
        Selection().clearSelection();
        // The selection's from here on
        Selection().addSelectionGate(new Gate(step.takes, step.external ? "" : document));
        gate = true;
        text = (step.several ? QObject::tr("%1: %2. Ctrl and click takes several, Enter ends "
                                           "them. Esc cancels.")
                             : QObject::tr("%1: %2. Esc cancels."))
                   .arg(menuText, step.what);
        if (viewers().empty()) {
            text += QLatin1Char(' ') + QObject::tr("No 3D view is open: pick in the tree.");
        }
        // as long as it asks: no timeout (a negative one)
        getMainWindow()->showMessage(text, -1);
        reminder.start(300);
        using enum InputHint::UserInput;
        std::list<InputHint> hints {{QObject::tr("%1 pick"), {{MouseLeft}}}};
        if (step.several) {
            hints.push_back({QObject::tr("%1 add"), {{ModifierCtrl, MouseLeft}}});
            hints.push_back({QObject::tr("%1 finish"), {{KeyReturn}}});
        }
        hints.push_back({QObject::tr("%1 cancel"), {{KeyEscape}}});
        getMainWindow()->showHints(hints);
    }

    void finishStep()
    {
        const auto now = selected();
        if (now.empty()) {
            return;
        }
        picked.insert(picked.end(), now.begin(), now.end());
        steps.erase(steps.begin());
        if (!steps.empty()) {
            detachSelection();
            ask();
            attachSelection();
            return;
        }
        run();
    }

    void run()
    {
        const std::string name = command;
        const std::string docName = document;
        const auto all = picked;
        // The workbench goes by the view that is active after the command, in one change
        ViewWorkbench::Hold until;
        stop();
        auto& app = App::GetApplication();
        auto doc = app.getDocument(docName.c_str());
        auto cmd = Application::Instance->commandManager().getCommandByName(name.c_str());
        if (!doc || !cmd) {
            return;
        }
        // The document it was started in, wherever the picks were made
        if (app.getActiveDocument() != doc) {
            app.setActiveDocument(doc);
        }
        Selection().clearSelection();
        for (const auto& sel : all) {
            Selection().addSelection(sel.doc.c_str(), sel.obj.c_str(), sel.sub.c_str());
        }
        // Its step is that of an input in the view the user picks in
        struct Input
        {
            App::Document* doc {App::GetApplication().getInputDocument()};
            int view {App::GetApplication().getInputView()};
            ~Input()
            {
                App::GetApplication().setInputDocument(doc);
                App::GetApplication().setInputView(view);
            }
        } input;
        app.setInputDocument(doc);
        if (auto view = getMainWindow()->activeWindow()) {
            app.setInputView(view->undoViewId());
        }
        answering = name;
        try {
            cmd->invoke(0);
        }
        catch (...) {
            answering.clear();
            throw;
        }
        answering.clear();
    }

public:
    /// The command that runs with its picks now
    std::string answering;

private:
    std::string command;
    std::string document;
    QString menuText;
    /// What to do now, for the status bar
    QString text;
    QTimer reminder;
    std::vector<ModelPick::Step> steps;
    /// What was selected before, and the picks of the steps done
    std::vector<Picked> picked;
    QCursor cursor;
    /// Of the last click or key
    Qt::KeyboardModifiers modifiers;
    QPointer<Action> pressed;
    /// The one before, for the rest of the turn of the event loop
    QPointer<Action> releasing;
    bool gate {false};
    /// The step's pick is made, and its input not over yet
    bool taken {false};
    /// Counts the runs, for what is still on its way from one before
    unsigned long turn {0};
    std::unique_ptr<ViewWorkbench::Hold> hold;
    fastsignals::connection activated, closing;
};

}  // namespace

bool ModelPick::start(Command* cmd, std::vector<Step> steps,
                      const std::vector<App::DocumentObject*>& with)
{
    if (!cmd || steps.empty() || cmd->triggerSource() == Command::TriggerNone
        || !getMainWindow()) {
        return false;
    }
    // The click, and the Esc that ends it, are this window's
    if (refuseForBrowser(QObject::tr("%1: select what it is to work on first, then run it again.")
                             .arg(QCoreApplication::translate(cmd->className(),
                                                              cmd->getMenuText())
                                      .remove(QLatin1Char('&'))))) {
        return true;
    }
    Picker::instance().start(*cmd, std::move(steps), with);
    return true;
}

void ModelPick::stop()
{
    Picker::instance().stop();
}

bool ModelPick::isRunning()
{
    return Picker::instance().isRunning();
}

bool ModelPick::isAnswering(const Command* cmd)
{
    return cmd && Picker::instance().answering == cmd->getName();
}

bool ModelPick::onTriggered(const Command& cmd)
{
    auto& picker = Picker::instance();
    if (!picker.isRunning()) {
        return false;
    }
    if (picker.isOf(cmd)) {
        picker.stop();
        return true;
    }
    // One that only looks -- a zoom, a standard view -- goes with the pick
    if (cmd.getType() & (Command::AlterDoc | Command::ForEdit)) {
        picker.stop();
    }
    return false;
}
