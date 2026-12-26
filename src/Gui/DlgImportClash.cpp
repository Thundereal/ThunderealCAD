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

#ifndef _PreComp_
# include <QApplication>
# include <QCheckBox>
# include <QComboBox>
# include <QDialog>
# include <QDialogButtonBox>
# include <QHeaderView>
# include <QLabel>
# include <QPushButton>
# include <QTimer>
# include <QTreeWidget>
# include <QVBoxLayout>
#endif

#include <algorithm>
#include <map>
#include <set>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/Exception.h>

#include "DlgImportClash.h"
#include "DlgObjectSelection.h"
#include "MainWindow.h"
#include "MergeDocuments.h"
#include "WaitCursor.h"
#include "WorkerRecomputeGui.h"

using namespace Gui;

namespace
{
QString objectText(const App::DocumentObject* obj)
{
    const QString label = QString::fromUtf8(obj->Label.getValue());
    const QString name = QString::fromUtf8(obj->getNameInDocument());
    return label == name ? label : QStringLiteral("%1 (%2)").arg(label, name);
}
}  // namespace

bool Gui::askImportClashes(std::vector<App::Document::ImportClash>& clashes, bool* copyLook)
{
    if (clashes.empty())
        return true;
    QDialog dlg(getMainWindow());
    dlg.setObjectName(QStringLiteral("DlgImportClash"));
    dlg.setWindowTitle(QObject::tr("Objects already here"));
    auto layout = new QVBoxLayout(&dlg);
    auto intro = new QLabel(
        QObject::tr("These objects are already in %1. Assign: the object here takes the state "
                    "brought, and what links to it still does. Duplicate: a new object beside it. "
                    "The objects brought refer to each other as chosen: one assigned refers to a "
                    "duplicated one by its copy.")
            .arg(QString::fromUtf8(clashes.front().live->getDocument()->Label.getValue())),
        &dlg);
    intro->setWordWrap(true);
    layout->addWidget(intro);
    auto list = new QTreeWidget(&dlg);
    list->setObjectName(QStringLiteral("clashes"));
    list->setRootIsDecorated(false);
    list->setHeaderLabels({QObject::tr("Brought"), QObject::tr("Here"), QObject::tr("Take")});
    std::vector<QComboBox*> takes;
    for (std::size_t i = 0; i < clashes.size(); ++i) {
        const auto& c = clashes[i];
        auto item = new QTreeWidgetItem(list, {objectText(c.brought), objectText(c.live)});
        auto take = new QComboBox(list);
        take->setObjectName(QStringLiteral("take%1").arg(i));
        take->addItem(QObject::tr("Duplicate"));
        take->addItem(QObject::tr("Assign"));
        take->setCurrentIndex(c.assign ? 1 : 0);
        list->setItemWidget(item, 2, take);
        takes.push_back(take);
    }
    list->header()->setSectionResizeMode(QHeaderView::ResizeToContents);
    layout->addWidget(list);
    // Sec 35.18: what is assigned takes the look brought too, unless unchecked
    auto look = new QCheckBox(QObject::tr("Assigned objects take the look brought too"), &dlg);
    look->setObjectName(QStringLiteral("copyLook"));
    look->setChecked(true);
    layout->addWidget(look);
    auto buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel, &dlg);
    auto assignAll = buttons->addButton(QObject::tr("Assign all"), QDialogButtonBox::ActionRole);
    assignAll->setObjectName(QStringLiteral("assignAll"));
    auto duplicateAll =
        buttons->addButton(QObject::tr("Duplicate all"), QDialogButtonBox::ActionRole);
    duplicateAll->setObjectName(QStringLiteral("duplicateAll"));
    layout->addWidget(buttons);
    auto all = [&](int index) {
        for (auto take : takes)
            take->setCurrentIndex(index);
        dlg.accept();
    };
    QObject::connect(assignAll, &QPushButton::clicked, &dlg, [&]() { all(1); });
    QObject::connect(duplicateAll, &QPushButton::clicked, &dlg, [&]() { all(0); });
    QObject::connect(buttons, &QDialogButtonBox::accepted, &dlg, &QDialog::accept);
    QObject::connect(buttons, &QDialogButtonBox::rejected, &dlg, &QDialog::reject);
    dlg.resize(640, 320);
    if (dlg.exec() != QDialog::Accepted)
        return false;
    for (std::size_t i = 0; i < clashes.size(); ++i)
        clashes[i].assign = takes[i]->currentIndex() == 1;
    if (copyLook)
        *copyLook = look->isChecked();
    return true;
}

bool Gui::askPaste(App::Document* doc, const std::vector<App::DocumentObject*>& brought,
                   std::map<std::string, App::Document::ImportTake>& takes, bool* copyLook)
{
    takes.clear();
    // Paired by UID and type (sec 36.4); a copy beside its source in its
    // own document is no clash
    std::map<App::DocumentObject*, App::DocumentObject*> pairs;
    for (auto obj : brought) {
        if (!obj || !obj->isAttachedToDocument() || obj->getDocument() == doc
                || obj->getObjectUid().empty())
            continue;
        auto live = doc->getObjectByUid(obj->getObjectUid());
        if (live && live->getTypeId() == obj->getTypeId())
            pairs.emplace(obj, live);
    }
    if (pairs.empty())
        return true;
    // Listed from what nothing brought depends on, as a copy lists them
    const std::set<App::DocumentObject*> all(brought.begin(), brought.end());
    std::vector<App::DocumentObject*> roots;
    for (auto obj : brought) {
        if (!obj || !obj->isAttachedToDocument())
            continue;
        bool root = true;
        for (auto in : obj->getInList())
            root = root && !all.count(in);
        if (root)
            roots.push_back(obj);
    }
    DlgObjectSelection dlg(roots, getMainWindow());
    dlg.setObjectName(QStringLiteral("DlgPasteSelection"));
    dlg.setWindowTitle(QObject::tr("Paste: objects already here"));
    dlg.setPaste(doc, pairs);
    // Sec 35.18: what is assigned takes the look brought too, unless unchecked
    auto look = new QCheckBox(QObject::tr("Assigned objects take the look brought too"));
    look->setObjectName(QStringLiteral("copyLook"));
    look->setChecked(true);
    dlg.addCheckBox(look);
    if (dlg.exec() != QDialog::Accepted)
        return false;
    if (copyLook)
        *copyLook = look->isChecked();
    for (const auto& [obj, take] : dlg.getTakes()) {
        if (obj->isAttachedToDocument())
            takes[obj->getNameInDocument()] = take;
    }
    return true;
}

namespace
{
void makePastedHere(App::Document* doc, const std::vector<App::DocumentObject*>& pasted)
{
    try {
        Gui::WaitCursor wait;
        doc->recomputeAlone(pasted);
    }
    catch (Base::Exception& e) {
        // the paste stands: what was not made is marked, as all of it was
        e.ReportException();
    }
    catch (std::exception& e) {
        Base::Console().Error("Recompute of what was pasted: %s\n", e.what());
    }
}

/// What a paste brought into a document and is a worker's to make, kept
/// until the step of the paste is closed (handPastedOver())
struct Waiting
{
    std::vector<long> ids;
    bool mayCrash = false;
    unsigned serial = 0;
};

std::map<const App::Document*, Waiting>& waiting()
{
    static std::map<const App::Document*, Waiting> all;
    // A document closed meanwhile: nothing of it is handed over
    static fastsignals::scoped_connection closed =
        App::GetApplication().signalDeleteDocument.connect(
            [](const App::Document& doc) { all.erase(&doc); });
    return all;
}

void handOverNow(App::Document* doc, const std::vector<App::DocumentObject*>& there,
                 bool mayCrash)
{
    if (there.empty() || Gui::recomputeTheseByWorkers(*doc, there))
        return;
    if (mayCrash) {
        Base::Console().Warning("%s: what was pasted is a copy of an object that crashed a "
                                "worker, and no worker took it: it is not made here, and "
                                "stays marked\n", doc->Label.getValue());
        return;
    }
    makePastedHere(doc, there);
}

void handWaitingOver(App::Document* doc, unsigned serial)
{
    auto it = waiting().find(doc);
    if (it == waiting().end() || it->second.serial != serial)
        return;
    // Called from an event loop that a recompute or an undo runs -- the
    // next paste of a macro, made here, pumps one: the document is not
    // between steps, no worker would be given it and nothing could be made
    // here either. Again once that is over
    if (doc->testStatus(App::Document::Recomputing) || doc->isPerformingTransaction()) {
        // coarse, for it asks again and again (register 1230)
        QTimer::singleShot(100, Qt::CoarseTimer, qApp, [doc, serial]() {
            handWaitingOver(doc, serial);
        });
        return;
    }
    const Waiting kept = std::move(it->second);
    waiting().erase(it);
    // One undone meanwhile is gone; and where a script recomputed
    // meanwhile nothing waits any more
    std::vector<App::DocumentObject*> there;
    for (long id : kept.ids) {
        auto obj = doc->getObjectByID(id);
        if (obj && obj->isAttachedToDocument())
            there.push_back(obj);
    }
    if (std::none_of(there.begin(), there.end(), [](const App::DocumentObject* obj) {
            return obj->isTouched() || obj->mustRecompute();
        }))
        return;
    handOverNow(doc, there, kept.mayCrash);
}
}  // namespace

bool Gui::makePasted(App::Document* doc, const std::vector<App::DocumentObject*>& pasted,
                     const std::vector<App::DocumentObject*>& originals)
{
    if (!doc || pasted.empty())
        return false;
    // A document that skips recomputes makes nothing, here or in a worker
    if (doc->testStatus(App::Document::SkipRecompute))
        return false;
    // Nor is there anything to hand over where nothing pasted waits: an
    // object with no shape to name comes whole, as its original was
    if (std::none_of(pasted.begin(), pasted.end(), [](const App::DocumentObject* obj) {
            return obj && (obj->isTouched() || obj->mustRecompute());
        }))
        return false;
    // With a paste before it still waiting for its hand-over -- a macro's
    // second paste, no event between the two -- this one is made here, as
    // it is with the workers busy; but not one that may crash
    const bool behind = waiting().count(doc) != 0;
    if ((!behind || pastedMayCrash(originals)) && pastedAreForWorkers(*doc, originals))
        return true;
    makePastedHere(doc, pasted);
    return false;
}

void Gui::handPastedOver(App::Document* doc, const std::vector<App::DocumentObject*>& pasted,
                         const std::vector<App::DocumentObject*>& originals)
{
    if (!doc)
        return;
    std::vector<App::DocumentObject*> there;
    for (auto obj : pasted) {
        if (obj && obj->isAttachedToDocument() && obj->getDocument() == doc)
            there.push_back(obj);
    }
    if (there.empty())
        return;
    const bool mayCrash = pastedMayCrash(originals);
    auto it = waiting().find(doc);
    if (it == waiting().end() && !doc->hasPendingTransaction()) {
        handOverNow(doc, there, mayCrash);
        return;
    }
    // The step of the paste is still open: the command that pasted holds
    // its commit to its own end (App::AutoTransaction). Handed over now,
    // the workers' copy could not be a version of the log, which is taken
    // between steps: it would be the document saved whole, on this thread,
    // and opened whole by each worker -- 3.8 s of a paste of 200 boxes that
    // took 4.5 s, and 1.2 s of every one after it. Handed over from the
    // event loop instead, once the command is back and its step closed, as
    // the property editor hands an edit over after closing its own
    static unsigned serials = 0;
    const bool first = it == waiting().end();
    Waiting& kept = waiting()[doc];
    for (auto obj : there)
        kept.ids.push_back(obj->getID());
    kept.mayCrash = kept.mayCrash || mayCrash;
    if (first) {
        const unsigned serial = kept.serial = ++serials;
        QTimer::singleShot(0, qApp, [doc, serial]() { handWaitingOver(doc, serial); });
    }
}

bool Gui::pasteAsked(App::Document* doc,
                     const std::function<std::unique_ptr<std::istream>()>& open,
                     const char* transaction,
                     std::vector<App::DocumentObject*>& imported,
                     std::vector<App::DocumentObject*>* originals)
{
    // Answered before the step opens (37.7 item 13): a served client's
    // undo meanwhile has no step to close, and a client's write is a step
    // of its own, not the paste's. One a scan missed is duplicated, as
    // nothing answered it.
    App::Document::ImportClashScope scope(App::Document::ImportClashScope::Answered);
    std::string from;
    std::vector<std::string> uids;
    if (auto in = open())
        uids = MergeDocuments::scanUids(*in, from);
    if (originals) {
        // What the stream was copied from, where its document is open
        for (auto source : App::GetApplication().getDocuments()) {
            if (source->TransientDir.getStrValue() != from)
                continue;
            for (const auto& uid : uids) {
                if (auto obj = source->getObjectByUid(uid))
                    originals->push_back(obj);
            }
        }
    }
    bool clash = false;
    if (from != doc->TransientDir.getStrValue()) {
        for (const auto& uid : uids)
            clash = clash || doc->getObjectByUid(uid) != nullptr;
    }
    if (clash) {
        // The stream read once more, into a scratch document, for the
        // dialog to show what it brings and what depends on what
        auto& app = App::GetApplication();
        const std::string name = app.getUniqueDocumentName("PasteLook");
        App::Document* scratch = app.newDocument(name.c_str(), name.c_str(), false, true, false);
        struct Closer
        {
            std::string name;
            ~Closer()
            {
                App::GetApplication().closeDocument(name.c_str());
            }
        } closer {scratch->getName()};
        std::vector<App::DocumentObject*> objs;
        std::map<std::string, std::string> streamName;   // scratch name -> the stream's
        {
            App::Document::ImportClashScope duplicate(App::Document::ImportClashScope::Duplicate);
            MergeDocuments look(scratch);
            auto in = open();
            if (!in)
                return false;
            objs = look.importObjects(*in);
            for (const auto& kv : look.names())
                streamName[kv.second] = kv.first;
        }
        std::map<std::string, App::Document::ImportTake> takes;
        bool copyLook = true;
        if (!askPaste(doc, objs, takes, &copyLook))
            return false;
        scope.copyLook = copyLook;
        for (const auto& [name, take] : takes) {
            auto it = streamName.find(name);
            scope.answers[it != streamName.end() ? it->second : name] = take;
        }
    }
    auto in = open();
    if (!in)
        return false;
    doc->openTransaction(transaction);
    MergeDocuments merge(doc);
    imported = merge.importObjects(*in);
    return true;
}

ImportClashAsk::ImportClashAsk()
    : App::Document::ImportClashScope(Ask)
{
    ask = [this](std::vector<App::Document::ImportClash>& clashes) {
        bool look = true;
        const bool ok = askImportClashes(clashes, &look);
        copyLook = look;
        _all = ok && !clashes.empty();
        for (const auto& c : clashes)
            _all = _all && c.assign;
        return ok;
    };
}
