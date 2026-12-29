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

#ifndef APP_WORKER_RECOMPUTE_H
#define APP_WORKER_RECOMPUTE_H

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

#include <fastsignals/signal.h>

#include <FCGlobal.h>

#include "WorkerPool.h"

namespace App
{

class Document;
class DocumentObject;

/** A document's recompute made by its worker processes, the second client of
 * the pool (docs/WorkerProcess.md sec 19). start() hands what a recompute
 * would reach to a worker, which recomputes it on its copy and writes what
 * each execute() wrote; this process carries on meanwhile. When the result
 * comes, a recompute is run here in which each object is made from the
 * worker's values instead of executing (RecomputeHook): the signals, the
 * touched state, the errors and the log's record are a recompute's.
 *
 * Nothing depends on it for correctness: a recompute the workers did not
 * make leaves the document touched, as it was. A change of what the job
 * reads drops it; a recompute run here meanwhile takes its result if it
 * came, waits for it if it is being made, and else does it itself.
 */
class AppExport WorkerRecompute
{
public:
    struct Info
    {
        bool running = false;  ///< with a worker, or come and not put in yet
        long started = 0;      ///< handed to workers, this document
        long applied = 0;      ///< of them, put in here
        long borrowed = 0;     ///< of them, taken by a recompute run here
        long cancelled = 0;    ///< dropped: the design changed, or cancel()
        long failed = 0;       ///< the worker could not make it
        long unfit = 0;        ///< the worker cannot make it faithfully
        // Of the last one put in:
        long objects = 0;      ///< what it asked for
        long supplied = 0;     ///< objects made from the worker's values
        long executedHere = 0; ///< objects executed here all the same
        long madeHere = 0;     ///< of the others, executed here by their type
        /// of the others, a split one's joins: sent to no worker (sec 59)
        long joinedHere = 0;
        long unused = 0;       ///< objects the worker made that were not asked
        /// recomputed after the one whose execute() ran them there (sec 46)
        long inner = 0;
        /// The first of those executed here, by name, for a look
        std::vector<std::string> executedHereNames;
        /// Of the last one started: each object a worker left to be made
        /// here because its code used what the worker only stands in for
        /// (docs/WorkerProcess.md sec 72) -- or, `object` empty, the reason
        /// that took the whole job back for it. `builtin`: the code is the
        /// install's, which a worker is to make itself (sec 73)
        struct Faked
        {
            std::string object;
            std::string label;
            std::string cls;
            std::string used;
            bool builtin = true;
        };
        std::vector<Faked> faked;
        /// Of the last one started, for a look (register 437): the objects
        /// of its jobs a recompute would run here when it was handed over,
        /// and those the worker's copy would run once brought to the same
        /// row -- in error, an enforced recompute, or a property that reads
        /// touched, a changed link target included: the test the recompute
        /// skips an object by
        std::vector<std::string> wouldRunHere;
        std::vector<std::string> wouldRunThere;
        bool byId = false;     ///< its strings taken in under their ids
        std::string byContentWhy;  ///< why not, when they were read by content
        double workerSeconds = 0;  ///< the worker's recompute
        double applySeconds = 0;   ///< putting it in here, the views included
        /// Where the time of the last one put in went, in seconds on this
        /// process's clock (docs/WorkerProcess.md sec 53). Of a split one,
        /// the part that came last.
        struct Times
        {
            double start = 0;     ///< in start(): the copy's version, the jobs
            double queued = 0;    ///< submitted, until handed to its worker
            double setup = 0;     ///< of that, the worker opening or moving its copy
            double job = 0;       ///< the worker's handler, as it said
            double returned = 0;  ///< handed to the worker, until the result is read here
            double held = 0;      ///< the result read here, until its put-in starts
            double read = 0;      ///< reading the result's file and its tables
            double apply = 0;     ///< the put-in: applySeconds
            double total = 0;     ///< start() called, until the put-in is over
        };
        Times times;
        std::size_t bytes = 0;     ///< its file
        /// Why the last one was not started, made or put in
        std::string reason;
        /// Objects whose recompute crashed a worker on what they read now:
        /// not executed in this process (docs/WorkerProcess.md sec 34)
        std::vector<std::string> crashed;
        /// Objects that crashed a worker and were tried again since: a
        /// recompute reaching one is handed to a worker, until a worker has
        /// made it Workers/RiskyClearAfter times (sec 56)
        std::vector<std::string> risky;
        /// Recomputes asked of this process that a worker made first, for
        /// reaching an object that crashed one before (sec 37)
        long handedOver = 0;
        /// Recomputes split over workers (secs 42, 44); of the last one
        /// split, the seconds it was expected to save and the objects of
        /// each part (what two read is in both)
        long split = 0;
        /// Of the last one asked to split: the parts the pool could run
        /// side by side at that moment (WorkerPool::sideBySide, sec 79),
        /// the most it was split into
        long splitWorkers = 0;
        /// Of the last one asked to split that would have needed a worker
        /// yet to start: the start it was weighed with (sec 83), 0 for none
        double splitStartWeighed = 0;
        double splitSaving = 0;
        std::vector<long> splitObjects;
        /// Of the last one split, the joins left out of its parts: cheap
        /// objects reading more than one, made here (sec 59)
        long splitJoins = 0;
        /// Of the last one put in: objects made from the values of a part
        /// other than the first
        long suppliedSecond = 0;
        /// Of the last one put in: objects of a part that was dropped, and
        /// the joins over it, left to the next recompute, not executed here (sec 77)
        long leftOut = 0;
    };

    /** Hand the recompute of `objs` -- with none, of what is touched -- and
     * of everything depending on them to the document's workers. False,
     * `why` set, when it cannot be: no workers, nothing to recompute, one
     * with the workers already. A document that skips recomputes
     * (Document::SkipRecompute) is handed over only with `force`, as
     * Document::recompute() makes it only when forced; the result is then
     * put in forced too.
     */
    static bool start(Document& doc, const std::vector<DocumentObject*>& objs = {},
                      std::string* why = nullptr, bool force = false);
    /// Whether one is with the workers, or has come and is not put in yet
    static bool running(const Document& doc);
    /// Take in what comes, putting in a result that came, until none is
    /// running or `seconds` pass (< 0: no end); true if none is
    static bool wait(Document& doc, double seconds = -1);
    /// Drop the one running, its result not put in
    static void cancel(Document& doc, const std::string& why);
    static Info info(const Document& doc);
    /// Where the one with the workers is, for a progress bar
    /// (docs/WorkerProcess.md sec 104)
    struct Progress
    {
        bool running = false;   ///< as running()
        bool applying = false;  ///< its result being put in here
        long parts = 0;         ///< its jobs, one each part
        long results = 0;       ///< of them, come and not put in yet
        double seconds = 0;     ///< since it was handed over
        /// Its jobs, each with its worker or waiting for one; and, while
        /// one waits, the workers starting or opening their copy
        std::vector<WorkerPool::Progress> workers;
    };
    static Progress progress(const Document& doc);

    /** What the recompute of `objs` -- with none, of what is touched --
     * would take here, in seconds (docs/WorkerProcess.md sec 28, 122): for
     * each object it reaches, what its recompute took in this process when
     * it was last made here, its views and all. One a worker made since:
     * the worker's execute() and what this process added to its own
     * execute() the last time. One never made here -- pasted and made by a
     * worker, say -- counts for the worker's execute() alone, which is
     * less than it would take here; one not made since trackTimes() began,
     * for the most it took in the log's recompute records (sec 30).
     * `unknown`, if given, counts the objects it reaches with none of
     * these, which count for nothing.
     */
    static double expectedSeconds(const Document& doc,
                                  const std::vector<DocumentObject*>& objs = {},
                                  long* unknown = nullptr);
    /** What `obj` alone took when it was last made, in seconds, as
     * expectedSeconds() counts one object; 0 when that is not known. A copy
     * has no time of its own, and its original's is the best guess of it
     * (register 1003).
     */
    static double tookSeconds(const DocumentObject& obj);
    /// Note from now what each object's recompute here takes, for
    /// expectedSeconds(); once is enough
    static void trackTimes();
    /// What `obj` took, all of it, where it is made on after its recompute
    /// returned -- a TechDraw view's threads (sec 39): its time from then
    static void noteSeconds(const DocumentObject& obj, double seconds);
    /// What `obj`'s execute() alone took in a recompute of its document
    /// here: Document::recompute()'s, for expectedSeconds() to tell it from
    /// what this process adds to it
    static void noteExecuted(const DocumentObject& obj, double seconds);
    /** What the observers of an object take while its execute() runs here:
     * its views first, brought up to date as each property is written,
     * inside the execute(). A worker has none of them, so this is most of
     * what a recompute costs here beyond what a worker measures (register
     * 1086). One stands around the execute() (Document::recompute());
     * DocumentObject::onChanged() tells it what the observers of a write
     * took. Nested, the inner one's time counts for the outer too.
     */
    class AppExport ObserverClock
    {
    public:
        explicit ObserverClock(bool on = true);
        ~ObserverClock();
        ObserverClock(const ObserverClock&) = delete;
        ObserverClock& operator=(const ObserverClock&) = delete;
        /// What observers took since it was made
        double seconds() const;
        /// Whether one is standing: asked before a clock is read
        static bool timing();
        /// What the observers of a property written took
        static void note(double seconds);

    private:
        bool on;
        double outer = 0;
    };

    /** Whether the recompute of `objs` -- with none, of what is touched --
     * reaches an object whose recompute crashed a worker (Info::crashed),
     * now or before its input changed since: one to hand to a worker
     * whatever it is expected to take (docs/WorkerProcess.md sec 34).
     */
    static bool risky(const Document& doc, const std::vector<DocumentObject*>& objs = {});
    /// Whether `obj` is not executed in this process: its recompute crashed
    /// a worker on what it reads now
    static bool crashed(const DocumentObject& obj);
    /** What is kept of `obj` having crashed a worker, for a copy of it to
     * take along (docs/WorkerProcess.md sec 121): CrashRefused, it is not
     * executed on what it reads now, here or there; CrashRisky, a recompute
     * reaching it is a worker's first. 0 where nothing is kept. Kept by
     * name and document, and for this run of the program only.
     */
    enum CrashRecord
    {
        CrashRefused = 1,
        CrashRisky = 2,
    };
    static int crashRecord(const DocumentObject& obj);
    /// `copy`, made of an object with that crashRecord(), is known by it
    /// too: it reads what its original read. Refused, it is left in an
    /// error that says so
    static void inheritCrashRecord(DocumentObject& copy, int record);

    /** Objects of `type`, and of what is derived from it, are made in the
     * asking process, never of a worker's values: a module says so of its
     * own, as it is loaded, where what they show is not all in what a save
     * writes, or where a value put in would be taken for the user's (an
     * annotation's drawing and its plane, docs/WorkerProcess.md sec 123).
     * For what is quickly made
     */
    static void makeHere(const Base::Type& type);

    /// In a worker: whether its last recompute job sent the value of
    /// `prop` of `obj` (docs/WorkerProcess.md sec 29)
    static bool sent(const std::string& obj, const std::string& prop);

    /** In a worker: `doc` has its values as they were saved, and its
     * objects are told so next (DocumentObject::onDocumentRestored()). What
     * they change of them then -- a page draws its views -- is kept as it was
     * read, which is what the asking process has: a recompute writing the
     * same again tells of no change, and its value is sent all the same
     * (docs/WorkerProcess.md sec 133). Nothing in any other process
     */
    static void valuesRead(Document& doc);

    /// In a worker: it opens a job's copy next, and with false has opened it
    static void openingCopy(bool on);

    /// Not of the design: a value no save writes -- a shape's cache, made on
    /// demand by whoever asks -- and the document's bookkeeping in a name of
    /// upstream's (`_ObjectUUID`, Property::Legacy) are each process's own
    static bool notSaved(const Property& prop);

    /** In a worker: the object being executed used `what`, a part of
     * FreeCADGui or a view object the worker only stands in for
     * (freecad.worker_gui). Its value is not sent: the asking process
     * executes it itself, and says why (docs/WorkerProcess.md sec 72).
     * Nothing outside an execute
     */
    static void noteFaked(const std::string& what);
    /** In a worker: the object being executed did `what` (JSON, from
     * freecad.worker_gui) to a view the worker has only the saved values
     * of -- set a view property, called a view provider's method. Sent with
     * its values, done again to the view provider where they are put in
     * (docs/WorkerProcess.md sec 73). Nothing outside an execute
     */
    static void noteViewWrite(const std::string& what);
    /** What the GUI's active 3D view is, as JSON ({"direction": [x, y, z]}),
     * asked as a recompute is handed to a worker: an execute that reads the
     * view -- Draft's get_normal turns a plane's normal toward the camera --
     * reads it there as here (freecad.worker_gui.worker_active_view,
     * docs/WorkerProcess.md sec 73). Set by the GUI; empty for none
     */
    static void setViewState(std::function<std::string()> state);

    /** A request that lives one job (docs/WorkerProcess.md sec 115): what
     * an object is asked here beside its values -- TechDraw's Redraw Page,
     * which draws a view its page holds -- that no property says, so the
     * copy has no way to know it. `hint` is asked of each object a job
     * recomputes as the job is made; a non-empty answer goes with the job,
     * and in the worker `take` is given it before the recompute and an
     * empty string after it, so nothing of it is left for the next job.
     * Set by a module for its own objects; either may be empty for none
     */
    static void setJobHints(std::function<std::string(const DocumentObject&)> hint,
                            std::function<void(DocumentObject&, const std::string&)> take);

    /// Started, made, put in, dropped
    static fastsignals::signal<void(const Document&)> signalChanged;
};

}  // namespace App

#endif  // APP_WORKER_RECOMPUTE_H
