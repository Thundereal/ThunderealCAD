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

#include <algorithm>
#include <map>
#include <memory>
#include <set>
#include <string>

#include <QAbstractButton>
#include <QApplication>
#include <QGuiApplication>
#include <QKeyEvent>
#include <QMessageBox>
#include <QMetaObject>
#include <QPointer>
#include <QTimer>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/WorkerPool.h>
#include <App/WorkerRecompute.h>
#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Sequencer.h>

#include "Application.h"
#include "Control.h"
#include "MainWindow.h"
#include "ProgressBar.h"
#include "WorkerIndicator.h"
#include "WorkerRecomputeGui.h"
#include <App/WorkerParams.h>

FC_LOG_LEVEL_INIT("Workers", true, true)

using namespace Gui;

namespace
{

/// What the user asked to be recomputed -- Refresh, the migration prompt's
/// Yes -- kept until it is made: an edit under it drops the worker's job, and
/// it is then taken up again (register 1268; the user, 2026-12-10)
struct Asked
{
    /// By id: the objects it was to make
    std::set<long> objects;
    bool force = false;
    bool warnErrors = false;
    /// How often an edit dropped it
    int drops = 0;
};

/// After so many drops it is made here
constexpr int MostDrops = 3;

void takeUpAgain(const App::Document& doc, std::shared_ptr<Asked> asked);

/// What a document's recompute had come to when it was handed over: a
/// change of these says how it ended
struct Watch
{
    long applied = 0;
    long borrowed = 0;
    long failed = 0;
    long unfit = 0;
    long cancelled = 0;
    /// Asked for forced (Std_Refresh): run here that way if it comes to it
    bool force = false;
    /// Ending with an object in error is said in a box (the migration prompt)
    bool warnErrors = false;
    /// Set for one the user asked for: taken up again after an edit's drop
    std::shared_ptr<Asked> asked;
};

std::map<std::string, Watch>& watched()
{
    static std::map<std::string, Watch> map;
    return map;
}

Watch watchOf(const App::WorkerRecompute::Info& i)
{
    Watch w;
    w.applied = i.applied;
    w.borrowed = i.borrowed;
    w.failed = i.failed;
    w.unfit = i.unfit;
    w.cancelled = i.cancelled;
    return w;
}

void say(const QString& text, int ms = 0)
{
    if (auto mw = getMainWindow()) {
        mw->showMessage(text, ms);
    }
}

/// The box the migration prompt's recompute in process ends with when an
/// object is left in error: shown from the event loop, not from inside the
/// put-in that found it
void warnOfErrors(const std::string& name)
{
    QTimer::singleShot(0, [name]() {
        auto d = App::GetApplication().getDocument(name.c_str());
        if (!d) {
            return;
        }
        bool any = false;
        for (auto obj : d->getObjects()) {
            any = any || !obj->isValid();
        }
        if (any) {
            QMessageBox::critical(getMainWindow(),
                                  QObject::tr("Recompute error"),
                                  QObject::tr("Failed to recompute some document(s).\n"
                                              "Please check report view for more details."));
        }
    });
}

// ---------------------------------------------------------------------------
// The progress bar of a recompute made by workers (docs/WorkerProcess.md sec
// 104): a progress source of the status bar's bar, its rows read from
// WorkerRecompute::progress() at each tick of the bar's poll. Nothing here
// runs a sequencer or the event loop.

/// A document shown: from its hand-over until it is not running and its
/// late work (a drawing's views made on their threads) is over
struct Shown
{
    /// The most late work it had, for its count
    long lateMost = 0;
    fastsignals::scoped_connection lateEnded;
};

std::map<std::string, Shown>& shown()
{
    static std::map<std::string, Shown> map;
    return map;
}

const char* const SourceKey = "workers";

QString seconds(double s)
{
    return QObject::tr("%1 s").arg(static_cast<long>(s));
}

QString labelOf(const App::Document& doc, const std::string& name)
{
    auto obj = doc.getObject(name.c_str());
    return QString::fromUtf8(obj ? obj->Label.getValue() : name.c_str());
}

Base::SequencerManager::Info row(const QString& text, long done, long of, size_t depth)
{
    Base::SequencerManager::Info info;
    info.text = text.toStdString();
    info.total = of > 0 ? static_cast<size_t>(of) : 0;
    info.progress = of > 0 ? static_cast<size_t>(std::min(std::max(done, 0L), of)) : 0;
    info.depth = depth;
    info.mainThread = true;
    return info;
}

/// The most worker rows a document shows; the rest are summed in one
constexpr std::size_t MostWorkerRows = 8;

void documentRows(const App::Document& doc, Shown& entry, ProgressSources::Rows& rows)
{
    using Stage = App::WorkerPool::Progress::Stage;
    const QString label = QString::fromUtf8(doc.Label.getValue());
    const auto p = App::WorkerRecompute::progress(doc);
    if (!p.running) {
        const long late = static_cast<long>(doc.getLateWork().size());
        if (!late) {
            return;
        }
        entry.lateMost = std::max(entry.lateMost, late);
        rows.push_back(row(QObject::tr("%1: drawing views, %2 left").arg(label).arg(late),
                           entry.lateMost - late,
                           entry.lateMost,
                           0));
        return;
    }
    long done = 0;
    long of = 0;
    int making = 0;
    const App::WorkerPool::Progress* opening = nullptr;
    const App::WorkerPool::Progress* starting = nullptr;
    const App::WorkerPool::Progress* queued = nullptr;
    for (auto& w : p.workers) {
        switch (w.stage) {
            case Stage::Making:
                ++making;
                if (w.of > 0) {
                    done += std::min(w.done, w.of);
                    of += w.of;
                }
                break;
            case Stage::Opening:
                if (!opening) {
                    opening = &w;
                }
                break;
            case Stage::Starting:
                if (!starting) {
                    starting = &w;
                }
                break;
            case Stage::Queued:
                if (!queued) {
                    queued = &w;
                }
                break;
            default:
                break;
        }
    }
    // The document's own row: the stage the user waits on, its count where
    // it has one, and how long it has been in it where it has none
    QString text;
    long rootDone = 0;
    long rootOf = 0;
    if (p.applying) {
        text = QObject::tr("%1: putting the result in").arg(label);
    }
    else if (p.parts > 0 && p.results == p.parts) {
        text = QObject::tr("%1: reading the result").arg(label);
    }
    else if (making) {
        text = QObject::tr("%1: recomputing in %2 worker(s) -- %3")
                   .arg(label)
                   .arg(making)
                   .arg(seconds(p.seconds));
        rootDone = done;
        rootOf = of;
    }
    else if (opening) {
        text = QObject::tr("%1: a worker opening its copy -- %2")
                   .arg(label, seconds(opening->seconds));
        rootDone = opening->done;
        rootOf = opening->of;
    }
    else if (starting) {
        text = QObject::tr("%1: starting a worker -- %2").arg(label, seconds(starting->seconds));
    }
    else if (queued) {
        text = QObject::tr("%1: waiting for a worker -- %2").arg(label, seconds(queued->seconds));
    }
    else {
        text = QObject::tr("%1: recomputing by workers -- %2").arg(label, seconds(p.seconds));
    }
    rows.push_back(row(text, rootDone, rootOf, 0));
    // A row each worker: what it does, the object in hand, its count
    std::size_t shownRows = 0;
    long moreWorkers = 0;
    long moreDone = 0;
    long moreOf = 0;
    for (auto& w : p.workers) {
        QString line;
        switch (w.stage) {
            case Stage::Making:
                line = w.at.empty()
                    ? QObject::tr("worker %1: starting its job -- %2")
                          .arg(w.worker)
                          .arg(seconds(w.seconds))
                    : QObject::tr("worker %1: %2 -- %3")
                          .arg(w.worker)
                          .arg(labelOf(doc, w.at), seconds(w.seconds));
                break;
            case Stage::Opening:
                line = QObject::tr("worker %1: opening its copy -- %2")
                           .arg(w.worker)
                           .arg(seconds(w.seconds));
                break;
            case Stage::Starting:
                line = QObject::tr("worker %1: starting -- %2")
                           .arg(w.worker)
                           .arg(seconds(w.seconds));
                break;
            case Stage::Queued:
                line = QObject::tr("a part waiting for a worker -- %1").arg(seconds(w.seconds));
                break;
            default:
                continue;
        }
        if (shownRows < MostWorkerRows) {
            rows.push_back(row(line, w.done, w.of, 1));
            ++shownRows;
        }
        else {
            ++moreWorkers;
            if (w.of > 0) {
                moreDone += std::min(w.done, w.of);
                moreOf += w.of;
            }
        }
    }
    if (moreWorkers) {
        rows.push_back(row(QObject::tr("%1 more").arg(moreWorkers), moreDone, moreOf, 1));
    }
}

void progressRows(ProgressSources::Rows& rows)
{
    for (auto& [name, entry] : shown()) {
        if (auto doc = App::GetApplication().getDocument(name.c_str())) {
            documentRows(*doc, entry, rows);
        }
    }
}

/// What a stop would reach: running here, not being put in
std::vector<App::Document*> cancellable()
{
    std::vector<App::Document*> docs;
    for (auto& [name, entry] : shown()) {
        auto doc = App::GetApplication().getDocument(name.c_str());
        if (!doc) {
            continue;
        }
        const auto p = App::WorkerRecompute::progress(*doc);
        if (p.running && !p.applying) {
            docs.push_back(doc);
        }
    }
    return docs;
}

/// Shown no more where it is over; the source goes with the last
void progressSettle()
{
    for (auto it = shown().begin(); it != shown().end();) {
        auto doc = App::GetApplication().getDocument(it->first.c_str());
        if (!doc
            || (!App::WorkerRecompute::running(*doc) && doc->getLateWork().empty())) {
            it = shown().erase(it);
        }
        else {
            ++it;
        }
    }
    if (shown().empty()) {
        ProgressSources::remove(SourceKey);
    }
}

void progressChanged(const App::Document& doc)
{
    if (App::WorkerRecompute::running(doc)) {
        auto& entry = shown()[doc.getName()];
        if (!entry.lateEnded.connected()) {
            // Queued: what ends late work may run on another thread
            entry.lateEnded = const_cast<App::Document&>(doc).signalLateWorkEnded.connect(
                [](const App::Document&, const App::DocumentObject&) {
                    QMetaObject::invokeMethod(qApp, &progressSettle, Qt::QueuedConnection);
                });
        }
        entry.lateMost = 0;
        ProgressSources::set(SourceKey, &progressRows);
        return;
    }
    progressSettle();
}

void onChanged(const App::Document& doc)
{
    // The bar first: what is said below of the end is said after it goes
    progressChanged(doc);
    auto it = watched().find(doc.getName());
    if (it == watched().end()) {
        return;
    }
    App::WorkerRecompute::Info info = App::WorkerRecompute::info(doc);
    if (info.running) {
        return;
    }
    Watch was = it->second;
    watched().erase(it);
    const QString label = QString::fromUtf8(doc.Label.getValue());
    if (info.applied > was.applied || info.borrowed > was.borrowed) {
        QString text = QObject::tr("%1 recomputed by a worker: %2 s there, %3 s putting it in")
                           .arg(label)
                           .arg(info.workerSeconds, 0, 'f', 1)
                           .arg(info.applySeconds, 0, 'f', 1);
        if (info.applied > was.applied && info.leftOut > 0) {
            // A split one with a part an edit dropped: that part is left as
            // the edit left it (docs/WorkerProcess.md sec 77), and one the
            // user asked for is taken up again
            if (was.asked) {
                say(text, 8000);
                takeUpAgain(doc, was.asked);
                return;
            }
            text += QObject::tr("; %1 objects left to recompute, the design changed under them")
                        .arg(info.leftOut);
        }
        say(text, 8000);
        if (was.warnErrors) {
            warnOfErrors(doc.getName());
        }
        return;
    }
    if (info.cancelled > was.cancelled && info.failed == was.failed && info.unfit == was.unfit) {
        // One the user asked for does not end so (register 1268). Not when
        // it was stopped: that is the user's word too
        if (was.asked && App::WorkerPool::isDesignChanged(info.reason)) {
            say(QObject::tr("%1: the recompute by a worker was dropped (%2); it is taken up "
                            "again")
                    .arg(label, QString::fromUtf8(info.reason.c_str())),
                15000);
            takeUpAgain(doc, was.asked);
            return;
        }
        // An edit changed the design under it: what is touched stays
        // touched, as the edit leaves it, and the edit's own recompute --
        // the next one, here or by a worker -- makes it with the rest. Said
        // with how much that is. A drop that was no edit's never comes
        // here: it is handed over again, and failed the second time, which
        // is run here below (docs/WorkerProcess.md sec 92)
        int left = 0;
        for (auto obj : doc.getObjects()) {
            if (obj->isTouched() || obj->mustExecute() == 1) {
                ++left;
            }
        }
        say(QObject::tr("%1: the recompute by a worker was dropped (%2); %3 objects are left "
                        "for the next recompute")
                .arg(label, QString::fromUtf8(info.reason.c_str()))
                .arg(left),
            15000);
        return;
    }
    // Failed or unfit: the recompute asked for is run here
    FC_LOG(doc.getName() << ": recomputed here: " << info.reason);
    say(QObject::tr("%1: recomputing here: %2")
            .arg(label, QString::fromUtf8(info.reason.c_str())),
        8000);
    const std::string name = doc.getName();
    const bool force = was.force;
    const bool warnErrors = was.warnErrors;
    QTimer::singleShot(0, [name, force, warnErrors]() {
        auto d = App::GetApplication().getDocument(name.c_str());
        if (!d || App::WorkerRecompute::running(*d)) {
            return;
        }
        try {
            d->recompute({}, force);
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
        if (warnErrors) {
            warnOfErrors(name);
        }
    });
}

}  // namespace

namespace
{

/// A recompute made here although workers are on: said in the report view
/// once a document and reason, and the last on the worker button's tool tip
/// (report 294). Not for nothing to recompute, nor while workers are off
void saidMadeHere(const App::Document& doc, const std::string& why)
{
    // Not the passing ones either: a document busy, or its recompute with
    // the workers already, is no recompute made here instead; nor one that
    // skips recomputes, which this process does not make either
    if (why.empty() || why == "nothing to recompute" || why == "the document is busy"
        || why == "a recompute is with the workers already"
        || why == "the document skips recomputes" || !App::WorkerPool::supported()) {
        return;
    }
    // Once for each reason, not only for a reason other than the last: two
    // reasons taking turns are each said once
    static std::map<std::string, std::set<std::string>> told;
    static fastsignals::scoped_connection forget =
        App::GetApplication().signalDeleteDocument.connect([](const App::Document& d) {
            told.erase(d.getName());
        });
    const QString text = QObject::tr("%1: recomputed in this process, not by a worker: %2")
                             .arg(QString::fromUtf8(doc.Label.getValue()),
                                  QString::fromStdString(why));
    WorkerIndicator::noteMadeHere(text);
    if (!told[doc.getName()].insert(why).second) {
        return;
    }
    Base::Console().warning("%s\n", text.toUtf8().constData());
}

bool handOver(App::Document& doc, bool force = false, bool warnErrors = false,
              const std::vector<App::DocumentObject*>& objs = {},
              std::shared_ptr<Asked> asked = {})
{
    static fastsignals::scoped_connection conn =
        App::WorkerRecompute::signalChanged.connect(&onChanged);
    // A document closed is shown no more (sec 104)
    static fastsignals::scoped_connection closed =
        App::GetApplication().signalDeleteDocument.connect([](const App::Document& d) {
            auto it = shown().find(d.getName());
            if (it != shown().end()) {
                it->second.lateEnded.disconnect();
                shown().erase(it);
                if (shown().empty()) {
                    ProgressSources::remove(SourceKey);
                }
            }
        });
    if (App::WorkerRecompute::running(doc)) {
        // Asked again: a recompute here waits for it and takes its result
        return false;
    }
    std::string why;
    if (!App::WorkerRecompute::start(doc, objs, &why, force)) {
        FC_LOG(doc.getName() << ": not recomputed by a worker: " << why);
        saidMadeHere(doc, why);
        return false;
    }
    Watch watch = watchOf(App::WorkerRecompute::info(doc));
    watch.force = force;
    watch.warnErrors = warnErrors;
    watch.asked = std::move(asked);
    watched()[doc.getName()] = watch;
    say(QObject::tr("%1: recomputing in a worker process")
            .arg(QString::fromUtf8(doc.Label.getValue())));
    progressChanged(doc);
    return true;
}

// ---------------------------------------------------------------------------
// A recompute the user asked for and an edit dropped, taken up again
// (register 1268)

struct Waiting
{
    std::shared_ptr<Asked> asked;
    /// Looks passed with nothing under way
    int quiet = 0;
    /// Whether a recompute here ended since the drop: what it left in error
    /// it made, and has not to be made again
    bool remade = false;
    fastsignals::scoped_connection ended;
};

std::map<std::string, Waiting>& waiting()
{
    static std::map<std::string, Waiting> map;
    return map;
}

/// What of `asked` is still to be made, with what it depends on; empty when
/// an edit's own recompute has made it, or it is deleted
std::vector<App::DocumentObject*> stillToMake(const App::Document& doc, const Waiting& one)
{
    std::set<App::DocumentObject*> left;
    for (auto obj : doc.getObjects()) {
        if (one.asked->objects.count(obj->getID()) && obj->isDueForRecompute()
            && !(one.remade && obj->isError())) {
            left.insert(obj);
        }
    }
    std::set<App::DocumentObject*> all = left;
    for (auto obj : left) {
        for (auto dep : obj->getOutListRecursive()) {
            if (dep && dep->getDocument() == &doc && dep->isDueForRecompute()) {
                all.insert(dep);
            }
        }
    }
    return {all.begin(), all.end()};
}

/// In the middle of something of the user's: a step open (an edit, a panel
/// with a step of its own), a drag, an undo
bool underWay(const App::Document& doc)
{
    return doc.testStatus(App::Document::Recomputing) || doc.isPerformingTransaction()
        || doc.hasPendingTransaction() || App::WorkerRecompute::running(doc)
        || QApplication::mouseButtons() != Qt::NoButton;
}

void makeHere(App::Document& doc, const std::vector<App::DocumentObject*>& objs,
              const Asked& asked)
{
    const std::string name = doc.getName();
    const QString label = QString::fromUtf8(doc.Label.getValue());
    say(QObject::tr("%1: recomputing here, as the design changed under the worker %2 times")
            .arg(label)
            .arg(asked.drops),
        8000);
    try {
        doc.recompute(objs, asked.force);
    }
    catch (const Base::AbortException&) {
        // Stopped by the user: left marked, and no error
        say(QObject::tr("%1: the recompute was stopped; what is left is marked for the next one")
                .arg(label),
            15000);
        return;
    }
    catch (Base::Exception& e) {
        e.ReportException();
    }
    if (asked.warnErrors) {
        warnOfErrors(name);
    }
}

void lookAtWaiting()
{
    for (auto it = waiting().begin(); it != waiting().end();) {
        auto doc = App::GetApplication().getDocument(it->first.c_str());
        if (!doc
            || (doc->testStatus(App::Document::SkipRecompute) && !it->second.asked->force)) {
            it = waiting().erase(it);
            continue;
        }
        it->second.quiet = underWay(*doc) ? 0 : it->second.quiet + 1;
        ++it;
    }
    for (auto it = waiting().begin(); it != waiting().end(); ++it) {
        if (it->second.quiet < 3) {
            continue;
        }
        auto doc = App::GetApplication().getDocument(it->first.c_str());
        const std::vector<App::DocumentObject*> objs = stillToMake(*doc, it->second);
        const auto asked = it->second.asked;
        // Out before it is acted on: what is done may put it in again
        waiting().erase(it);
        if (objs.empty()) {
            // The edit's own recompute made it
            if (asked->warnErrors) {
                warnOfErrors(doc->getName());
            }
        }
        else if (asked->drops >= MostDrops
                 || !handOver(*doc, asked->force, asked->warnErrors, objs, asked)) {
            makeHere(*doc, objs, *asked);
        }
        // One at a look: the document's map may have changed
        return;
    }
}

void takeUpAgain(const App::Document& doc, std::shared_ptr<Asked> asked)
{
    static QTimer* timer = nullptr;
    if (!timer) {
        timer = new QTimer(qApp);
        timer->setInterval(200);
        QObject::connect(timer, &QTimer::timeout, qApp, []() {
            lookAtWaiting();
            if (waiting().empty()) {
                timer->stop();
            }
        });
        static fastsignals::scoped_connection closed =
            App::GetApplication().signalDeleteDocument.connect(
                [](const App::Document& d) { waiting().erase(d.getName()); });
    }
    ++asked->drops;
    const std::string name = doc.getName();
    Waiting& one = waiting()[name];
    one.asked = std::move(asked);
    one.quiet = 0;
    one.remade = false;
    one.ended = const_cast<App::Document&>(doc).signalRecomputeEnded.connect(
        [name](const App::Document&) {
            auto it = waiting().find(name);
            if (it != waiting().end()) {
                it->second.remade = true;
            }
        });
    timer->start();
}

}  // namespace

bool Gui::workerRecomputesToStop()
{
    return !cancellable().empty() || !waiting().empty();
}

int Gui::stopWorkerRecomputes()
{
    // What is still with the workers now: one put in meanwhile is left as
    // it came. Asked nothing: the Stop command's (Gui::BackgroundStop, 567)
    auto docs = cancellable();
    for (auto doc : docs) {
        App::WorkerRecompute::cancel(*doc, "stopped by the user");
    }
    // Nor is one an edit dropped taken up again: it is left marked
    const auto left = waiting().size();
    waiting().clear();
    return static_cast<int>(docs.size() + left);
}

bool Gui::recomputeByWorkers(App::Document& doc, bool force, bool warnErrors)
{
    App::WorkerRecompute::trackTimes();
    if (!App::WorkerParams::getRecomputeCommand()) {
        return false;
    }
    auto asked = std::make_shared<Asked>();
    asked->force = force;
    asked->warnErrors = warnErrors;
    // Asked again with one waiting to be taken up: this one makes it all
    if (auto it = waiting().find(doc.getName()); it != waiting().end()) {
        asked->warnErrors = warnErrors || it->second.asked->warnErrors;
        waiting().erase(it);
    }
    for (auto obj : doc.getObjects()) {
        if (obj->isDueForRecompute()) {
            asked->objects.insert(obj->getID());
            for (auto user : obj->getInListEx(true)) {
                if (user && user->getDocument() == &doc) {
                    asked->objects.insert(user->getID());
                }
            }
        }
    }
    const bool box = asked->warnErrors;
    return handOver(doc, force, box, {}, std::move(asked));
}

bool Gui::editRecomputeIsLong(const App::Document& doc)
{
    App::WorkerRecompute::trackTimes();
    if (!App::WorkerParams::getRecomputeEdits() || App::WorkerRecompute::running(doc)
        || !App::WorkerPool::supported()) {
        return false;
    }
    // One that crashed a worker before goes to a worker again, however
    // short: it may crash again (docs/WorkerProcess.md sec 34)
    if (App::WorkerRecompute::risky(doc)) {
        FC_LOG(doc.getName() << ": the edit's recompute reaches one that crashed a worker");
        return true;
    }
    const double expected = App::WorkerRecompute::expectedSeconds(doc);
    const double most = App::WorkerParams::getRecomputeEditSeconds();
    FC_LOG(doc.getName() << ": the edit's recompute is expected to take " << expected << " s");
    return expected >= most;
}

bool Gui::recomputeEditByWorkers(App::Document& doc)
{
    return App::WorkerParams::getRecomputeEdits() && handOver(doc);
}

bool Gui::pastedMayCrash(const std::vector<App::DocumentObject*>& originals)
{
    for (auto obj : originals) {
        if (!obj || !obj->isAttachedToDocument()) {
            continue;
        }
        if (App::WorkerRecompute::crashed(*obj)
            || App::WorkerRecompute::risky(*obj->getDocument(), {obj})) {
            return true;
        }
    }
    return false;
}

bool Gui::pastedAreForWorkers(const App::Document& doc,
                              const std::vector<App::DocumentObject*>& originals)
{
    App::WorkerRecompute::trackTimes();
    if (!App::WorkerParams::getRecomputeEdits() || !App::WorkerPool::supported()
        || doc.testStatus(App::Document::Recomputing)) {
        return false;
    }
    // One whose original crashed a worker goes to a worker, however short,
    // and is not made here with the workers busy either: it may crash as
    // its original did (docs/WorkerProcess.md sec 34)
    if (pastedMayCrash(originals)) {
        FC_LOG(doc.getName() << ": what was pasted is a copy of one that crashed a worker");
        return true;
    }
    if (App::WorkerRecompute::running(doc)) {
        return false;
    }
    // Long: one alone took what makes an edit long, or all of them four
    // times that. Many short ones between the two are made here: a
    // hand-over costs the window a copy of the document, which is more
    // than their making (200 boxes: 1.4 s made here)
    const double bar = App::WorkerParams::getRecomputeEditSeconds();
    const double barOfAll = 4 * bar;
    double expected = 0;
    double longest = 0;
    for (auto obj : originals) {
        if (obj && obj->isAttachedToDocument()) {
            const double took = App::WorkerRecompute::tookSeconds(*obj);
            expected += took;
            longest = std::max(longest, took);
        }
    }
    FC_LOG(doc.getName() << ": what was pasted is expected to take " << expected
                         << " s, the longest of it " << longest << " s");
    return longest >= bar || expected >= barOfAll;
}

bool Gui::recomputeTheseByWorkers(App::Document& doc,
                                  const std::vector<App::DocumentObject*>& objs)
{
    return !objs.empty() && App::WorkerParams::getRecomputeEdits()
        && handOver(doc, false, false, objs);
}

bool Gui::makeEditedFirst(App::DocumentObject& edited)
{
    App::WorkerRecompute::trackTimes();
    App::Document* doc = edited.getDocument();
    if (!doc || !App::WorkerParams::getRecomputeEdits() || App::WorkerRecompute::running(*doc)
        || !App::WorkerPool::supported() || doc->testStatus(App::Document::Recomputing)) {
        return false;
    }
    // What it reaches crashed a worker before: all of it to a worker, the
    // edited one too, however short (docs/WorkerProcess.md sec 34)
    if (App::WorkerRecompute::risky(*doc, {&edited})) {
        FC_LOG(edited.getFullName() << ": its recompute reaches one that crashed a worker");
        return true;
    }
    const std::vector<App::DocumentObject*> users = edited.getInList();
    if (users.empty()) {
        return false;
    }
    const double rest = App::WorkerRecompute::expectedSeconds(*doc, users);
    FC_LOG(edited.getFullName() << ": what uses it is expected to take " << rest << " s");
    if (rest < App::WorkerParams::getRecomputeEditSeconds()) {
        return false;
    }
    if (edited.isTouched() || edited.mustExecute()) {
        // Up to date once made, as a recompute of the document leaves it;
        // one in error stays touched, for the caller to tell
        if (doc->recomputeFeature(&edited) && edited.isValid()) {
            edited.purgeTouched();
        }
    }
    // Made: what uses it is what is left, and is made from it
    for (auto obj : edited.getInList()) {
        obj->enforceRecompute();
    }
    return true;
}
