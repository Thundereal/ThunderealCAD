/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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
#include <vector>

#include <QAction>
#include <QCoreApplication>
#include <QMetaObject>
#include <QThread>
#include <QTimer>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/PropertyLinks.h>

#include "Action.h"
#include "Application.h"
#include "Command.h"
#include "Document.h"
#include "RefreshState.h"

using namespace Gui;

RefreshBlock Gui::refreshBlock(const App::Document* doc)
{
    if (!doc) {
        return RefreshBlock::NoDocument;
    }
    // The load's claim (Application::refreshLiveLoad) covers the restore,
    // the view-provider drain and the visual drain; asked directly too, so
    // that a drain is never read as over before the claim says so
    if (doc->testStatus(App::Document::Restoring)) {
        return RefreshBlock::Loading;
    }
    if (doc->testStatus(App::Document::LiveImport)) {
        return doc->testStatus(App::Document::LiveLoad) ? RefreshBlock::Loading
                                                        : RefreshBlock::Importing;
    }
    if (Application::Instance) {
        auto guiDoc = Application::Instance->getDocument(doc);
        if (guiDoc && guiDoc->isRestoringViewProviders()) {
            return RefreshBlock::Loading;
        }
    }
    if (doc->testStatus(App::Document::Recomputing)) {
        return RefreshBlock::Recomputing;
    }
    if (doc->isPerformingTransaction()) {
        return RefreshBlock::Transaction;
    }
    if (doc->testStatus(App::Document::PartialDoc)) {
        return RefreshBlock::Partial;
    }
    if (doc->testStatus(App::Document::FrozenVersion)) {
        return RefreshBlock::Pinned;
    }
    return RefreshBlock::None;
}

bool Gui::refreshAble(const App::Document* doc)
{
    return refreshBlock(doc) == RefreshBlock::None && doc->mustExecute();
}

void Gui::showRefreshBlock(Command* cmd, RefreshBlock block, const App::Document* doc)
{
    Action* action = cmd ? cmd->getAction() : nullptr;
    if (!action) {
        return;
    }
    // Nothing to say without a document, nor when nothing blocks it: its
    // own tip, as the command sets it
    const QString why = block == RefreshBlock::None || block == RefreshBlock::NoDocument
        ? QString()
        : refreshBlockText(block, doc);
    static QString shown;
    static bool once = false;
    if (once && why == shown) {
        return;
    }
    once = true;
    shown = why;
    const QString own = QCoreApplication::translate(cmd->className(), cmd->getToolTipText());
    const QString title = QCoreApplication::translate(cmd->className(), cmd->getMenuText());
    if (why.isEmpty()) {
        action->setToolTip(own, title);
        const char* status = cmd->getStatusTip();
        action->setStatusTip(status && *status
                                 ? QCoreApplication::translate(cmd->className(), status)
                                 : own);
    }
    else {
        action->setToolTip(why + QStringLiteral("\n\n") + own, title);
        action->setStatusTip(why);
    }
}

QString Gui::refreshBlockText(RefreshBlock block, const App::Document* doc)
{
    const QString name = doc ? QString::fromUtf8(doc->getName()) : QString();
    switch (block) {
        case RefreshBlock::None:
            return {};
        case RefreshBlock::NoDocument:
            return QObject::tr("There is no active document to recompute");
        case RefreshBlock::Loading:
            return QObject::tr("The document is still loading, please wait...");
        case RefreshBlock::Importing:
            return QObject::tr("The document is busy importing, please wait...");
        case RefreshBlock::Recomputing:
            return QObject::tr("The document '%1' is being recomputed").arg(name);
        case RefreshBlock::Transaction:
            return QObject::tr("The document '%1' is being undone or redone").arg(name);
        case RefreshBlock::Partial:
            return QObject::tr("The document '%1' is partially loaded: reload it to recompute")
                .arg(name);
        case RefreshBlock::Pinned:
            return QObject::tr("The document '%1' is a pinned version, kept as it was saved")
                .arg(name);
    }
    return {};
}

std::string Gui::refreshBlockReason(RefreshBlock block, const App::Document* doc)
{
    const std::string name = doc ? doc->getName() : "";
    switch (block) {
        case RefreshBlock::None:
            return {};
        case RefreshBlock::NoDocument:
            return "there is no active document";
        case RefreshBlock::Loading:
            return "the document '" + name
                + "' is still loading, and it cannot be edited until that finishes. Looking,"
                  " selecting and moving the camera keep working";
        case RefreshBlock::Importing:
            return "the document '" + name
                + "' is still being imported into, and it cannot be edited until that"
                  " finishes. Looking, selecting and moving the camera keep working";
        case RefreshBlock::Recomputing:
            return "the document '" + name + "' is being recomputed";
        case RefreshBlock::Transaction:
            return "the document '" + name + "' is being undone or redone";
        case RefreshBlock::Partial:
            return "the document '" + name + "' is partially loaded: reload it to recompute";
        case RefreshBlock::Pinned:
            return "the document '" + name + "' is a pinned version, kept as it was saved";
    }
    return {};
}

namespace
{

Command* refreshCommand()
{
    if (!Application::Instance) {
        return nullptr;
    }
    return Application::Instance->commandManager().getCommandByName("Std_Refresh");
}

bool refreshShown()
{
    auto cmd = refreshCommand();
    auto action = cmd ? cmd->getAction() : nullptr;
    return action && action->action() && action->action()->isEnabled();
}

const App::Document* activeDocument()
{
    auto guiDoc = Application::Instance ? Application::Instance->activeDocument() : nullptr;
    return guiDoc ? guiDoc->getDocument() : nullptr;
}

bool onGuiThread()
{
    return qApp && QThread::currentThread() == qApp->thread();
}

/// Another document's transitions leave the button as it is
bool isActive(const App::Document& doc)
{
    return activeDocument() == &doc;
}

/// An object changed or touched. Lit, the button goes grey when something
/// now blocks a recompute: an undo or a redo says no start of its own, and
/// its first change is where it is seen. Grey for want of something to
/// recompute only, it is lit when this object must be -- asked of the
/// object, not of every object in the document, on each change
void touched(const App::DocumentObject& obj)
{
    // A change made off the GUI thread is no edit of the user's; the
    // recompute it belongs to says its own end
    if (!onGuiThread()) {
        return;
    }
    auto doc = obj.getDocument();
    auto active = activeDocument();
    if (!doc || !active) {
        return;
    }
    if (doc != active) {
        // An object of another document: the active one's recompute
        // reaches it where the active one links there (PropertyXLink), and
        // its mustExecute() says so -- the button lit when it is grey for
        // want of a touch and this object must be recomputed
        if (!refreshShown() && refreshBlock(active) == RefreshBlock::None
            && (obj.isTouched() || obj.mustExecute() == 1)
            && App::PropertyXLink::hasXLink(active)) {
            syncRefresh();
        }
        return;
    }
    const bool blocked = refreshBlock(doc) != RefreshBlock::None;
    if (refreshShown()) {
        if (blocked) {
            syncRefresh();
        }
        return;
    }
    if (!blocked && (obj.isTouched() || obj.mustExecute() == 1)) {
        syncRefresh();
    }
}

/// An object about to change, lit: an undo or a redo says no start of its
/// own, and its first change is where it is seen -- before the change, so
/// before the object's own onChanged (a Python feature's) runs in it
void aboutToChange(const App::DocumentObject& obj)
{
    if (!onGuiThread()) {
        return;
    }
    auto doc = obj.getDocument();
    if (doc && isActive(*doc) && refreshShown()
        && refreshBlock(doc) != RefreshBlock::None) {
        syncRefresh();
    }
}

/// An object made untouched: outside a recompute (which says its own end)
/// the button may have nothing left to recompute
void untouched(const App::DocumentObject& obj)
{
    auto doc = obj.getDocument();
    if (!doc || !isActive(*doc) || !refreshShown()
        || doc->testStatus(App::Document::Recomputing)) {
        return;
    }
    syncRefresh();
}

/// The per-document signals, connected as each document is made and let
/// go as it is deleted. Plain connections: a scoped one left in this static
/// at the exit would be let go from a document already gone
std::map<const App::Document*, std::vector<fastsignals::connection>>& perDocument()
{
    static std::map<const App::Document*, std::vector<fastsignals::connection>> map;
    return map;
}

void forgetDocument(const App::Document& doc)
{
    auto it = perDocument().find(&doc);
    if (it == perDocument().end()) {
        return;
    }
    for (auto& conn : it->second) {
        conn.disconnect();
    }
    perDocument().erase(it);
}

void watchDocument(const App::Document& d)
{
    auto& doc = const_cast<App::Document&>(d);
    auto onDoc = [](const App::Document& which) {
        if (!isActive(which)) {
            return;
        }
        syncRefresh();
        // Said from inside what still blocks it -- an undo of a step among
        // several being applied (Transaction::isApplying()): asked again as
        // the event loop is next reached, after it
        if (refreshBlock(&which) != RefreshBlock::None) {
            const std::string name = which.getName();
            QTimer::singleShot(0, qApp, [name]() {
                if (App::GetApplication().getDocument(name.c_str())) {
                    syncRefresh();
                }
            });
        }
    };
    auto& conns = perDocument()[&d];
    conns.emplace_back(doc.signalRecomputeEnded.connect(onDoc));
    conns.emplace_back(doc.signalUndo.connect(onDoc));
    conns.emplace_back(doc.signalRedo.connect(onDoc));
    conns.emplace_back(doc.signalAbortTransaction.connect(onDoc));
    conns.emplace_back(doc.signalTouchedObject.connect(&touched));
    conns.emplace_back(doc.signalPurgeTouchedObject.connect(&untouched));
}

}  // namespace

void Gui::syncRefresh()
{
    if (!onGuiThread()) {
        if (qApp) {
            QMetaObject::invokeMethod(qApp, []() { syncRefresh(); }, Qt::QueuedConnection);
        }
        return;
    }
    if (auto cmd = refreshCommand()) {
        cmd->testActive();
    }
}

void Gui::watchRefresh()
{
    static bool watching = false;
    if (watching) {
        return;
    }
    watching = true;
    // The application's own: never let go, the application outlives them
    static std::vector<fastsignals::connection> conns;
    auto& app = App::GetApplication();
    conns.emplace_back(app.signalNewDocument.connect(
        [](const App::Document& doc, bool) { watchDocument(doc); }));
    conns.emplace_back(app.signalDeleteDocument.connect(
        [](const App::Document& doc) { forgetDocument(doc); }));
    // The active document gone with it: said once it is gone
    conns.emplace_back(app.signalDeletedDocument.connect([]() { syncRefresh(); }));
    conns.emplace_back(app.signalBeforeRecomputeDocument.connect([](const App::Document& doc) {
        if (isActive(doc)) {
            syncRefresh();
        }
    }));
    conns.emplace_back(app.signalBeforeChangeObject.connect(
        [](const App::DocumentObject& obj, const App::Property&) { aboutToChange(obj); }));
    conns.emplace_back(app.signalChangedObject.connect(
        [](const App::DocumentObject& obj, const App::Property&) { touched(obj); }));
    for (auto doc : app.getDocuments()) {
        watchDocument(*doc);
    }
    if (Application::Instance) {
        conns.emplace_back(Application::Instance->signalActiveDocument.connect(
            [](const Gui::Document&) { syncRefresh(); }));
    }
}
