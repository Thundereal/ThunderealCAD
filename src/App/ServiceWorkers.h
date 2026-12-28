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

#ifndef APP_SERVICE_WORKERS_H
#define APP_SERVICE_WORKERS_H

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

#include <FCGlobal.h>

namespace App
{

/** Processes that do one kind of work for this one, with no document
 * (docs/WorkerProcess.md sec 65).
 *
 * A WorkerPool's workers hold a copy of a document and move along its log.
 * What is asked of these needs nothing of a document -- a shape to mesh is
 * sent whole -- so they hold none, are this process's rather than a
 * document's, and no change of a design reaches them. They are for work
 * whose crash or hang should not be this process's: a helper that dies
 * making a call, or runs past its time and is ended, is reported to the
 * caller, and another is started for the next call.
 *
 * call() blocks the thread it is made on, any thread, until the reply, the
 * helper's death or the timeout. Up to ServiceWorkers of
 * Preferences/Workers helpers (0, the default: one for each thread the
 * machine runs at once) serve the calls of several threads at once, each
 * owned by a thread of its own here. ServiceWorkersKept (2) of them stay
 * however long they are idle; the processes of the others end once idle
 * for ServiceIdleSeconds (30), and are started again when wanted
 * (docs/WorkerProcess.md sec 71).
 *
 * They do not take the machine's memory from it (sec 126). Under a floor
 * (LevelMemoryFloorMB of Preferences/View/Render) the helper that grew the
 * most over its call is ended, and its call is one of Reply::noMemory. And a
 * call is given to a helper only where there is room for what it may take
 * beside the others, or when it is the only one: until then it waits, unless
 * its thread is one that must not -- the application's, or one that came with
 * Python's lock.
 *
 * A call can be `Whole` (sec 127): its caller can do with nothing less, where
 * a view's can. That one waits for room on any thread, and if it was ended
 * beside others it is made once more with no other beside it.
 */
class AppExport ServiceWorkers
{
public:
    struct Reply
    {
        bool ok = false;
        /// The helper died making it, or ran past the timeout and was ended
        bool died = false;
        /// The helpers were stopped (stop(): the application is leaving)
        /// before it was made. Nothing is wrong with the request; it is
        /// just not to be made any more, here or anywhere.
        bool stopped = false;
        /// There was not the memory to make it: the helper said so, or was
        /// ended by the system for it. Not `died`: nothing is wrong with
        /// the request, and one that takes less may be made
        bool noMemory = false;
        /// Of `noMemory`: the bytes there were to be had for it, over the floor
        std::size_t room = 0;
        /// Why not ok; for a death how it ended, and the crash's first frames
        std::string error;
        std::string body;     ///< the handler's
        double seconds = 0;   ///< the call, end to end, on this process's clock
        double handler = 0;   ///< the handler's own time, as the helper says
        double started = 0;   ///< of `seconds`, a helper started for it
    };
    /// In a helper: what a kind does with a request, false with `error`
    /// set for a failure
    using Handler =
        std::function<bool(const std::string& request, std::string& reply, std::string& error)>;
    /// A kind a helper runs; registered by the module the call names
    static void registerKind(const std::string& kind, Handler handler);

    enum class Need
    {
        Best,   ///< less will do where there is not the memory: a view's mesh
        Whole,  ///< this or nothing: what somebody asked for
    };

    /// Have a helper do `kind` with `request`. `module`, if not empty, is
    /// imported by the helper before its first call of the kind. A timeout
    /// of 0 or less is none. `mayTake`: the memory it is reckoned to take, where
    /// the caller can tell; it has a call wait for less room than the size of
    /// its request would, never for more
    static Reply call(const std::string& kind, const std::string& module,
                      const std::string& request, double timeoutSeconds,
                      Need need = Need::Best, std::size_t mayTake = LargeReserve);

    /// The room a call waits for beside others: one with a small request
    static constexpr std::size_t SmallReserve = std::size_t(64) << 20;
    /// and one with a large request, of which nothing more is known
    static constexpr std::size_t LargeReserve = std::size_t(512) << 20;

    /// Whether a call can go to a helper with nothing made for it first:
    /// there is a Qt application, and this process is no worker, which starts
    /// none of its own but for an export
    static bool ready();
    /// In a worker: from here on it makes an export, whose meshes helpers
    /// make as in the program; false once it is made, and they are ended
    static void setForAnExport(bool on);

    struct Info
    {
        int helpers = 0;   ///< running
        int spawned = 0;   ///< ever
        int limit = 0;     ///< the most at once (ServiceWorkers, 0 for one a thread)
        long idleEnded = 0;  ///< ended idle, past ServiceWorkersKept (sec 71)
        long calls = 0;
        long died = 0;
        double seconds = 0;  ///< all calls', end to end
        double handler = 0;  ///< all calls', the handlers' own
        std::size_t sent = 0;      ///< bytes of requests
        std::size_t received = 0;  ///< bytes of replies
        std::vector<long> pids;
        std::string directory;  ///< the helpers' logs
        long memoryEnded = 0;   ///< ended for the machine's memory
        long waited = 0;        ///< calls that waited for room
        long again = 0;         ///< Need::Whole ones made once more, alone
        std::size_t most = 0;   ///< the most the helpers held at once, as seen
    };
    static Info info();
    /// The bytes that can be had now with the floor kept: 0 for none
    static std::size_t room();
    /// The most room a receive buffer keeps once its message is taken; one
    /// with more is emptied to none (docs/WorkerProcess.md sec 91)
    static constexpr std::size_t HeldMost = std::size_t(1) << 20;
    /// The room the helpers' receive buffers here hold now, all of them: a
    /// test's and diagnostics' door
    static std::size_t held();
    /// On the application's thread, as it starts: the parameters the helpers
    /// are started by read there, and read again there as they change. A
    /// call comes on any thread, and a parameter group is not to be read
    /// beside the thread that writes it (docs/WorkerProcess.md sec 77)
    static void init();
    /// End the helpers; a call after starts them again
    static void stop();
    /// The helper's loop (FreeCAD._serveService()): its exit code
    static int serve();
};

}  // namespace App

#endif  // APP_SERVICE_WORKERS_H
