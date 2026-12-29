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
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <condition_variable>
#include <deque>
#include <filesystem>
#include <map>
#include <memory>
#include <mutex>
#include <new>
#include <random>
#include <set>
#include <sstream>
#include <thread>

#include <QCoreApplication>
#include <QElapsedTimer>
#include <QLocalServer>
#include <QLocalSocket>
#include <QProcess>
#include <QProcessEnvironment>
#include <QSemaphore>
#include <QStringList>
#include <QThread>
#include <QTimer>

#ifndef FC_OS_WIN32
#include <cerrno>
#include <csignal>
#include <unistd.h>
#endif

#include <nlohmann/json.hpp>
#include <xercesc/framework/MemBufFormatTarget.hpp>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/Parameter.h>
#include <Base/Stream.h>
#include <Base/SystemMemory.h>

#include "Application.h"
#include "LocalSockets.h"
#include "ServiceWorkers.h"
#include "WorkerCrash.h"
#include "WorkerPool.h"
#include <App/WorkerParams.h>
#include <Base/ChildProcess.h>

FC_LOG_LEVEL_INIT("ServiceWorkers", true, true)

using namespace App;
using json = nlohmann::json;

namespace
{

constexpr const char* ServerVariable = "THUNDEREAL_SERVICE_SERVER";
constexpr const char* TokenVariable = "THUNDEREAL_SERVICE_TOKEN";

/** What the helpers are started by, read on the application's thread
 * (ServiceWorkers::init()): a call comes on a thread of the compute pool,
 * an owner's loop on its own, and a parameter group has no lock -- a read
 * beside the application's write of the same group walks a tree being
 * changed (docs/WorkerProcess.md sec 77).
 */
struct Settings
{
    long workers = 0;   ///< ServiceWorkers
    long kept = 2;      ///< ServiceWorkersKept
    double idle = 30.0; ///< ServiceIdleSeconds
    std::string command;  ///< Command
    long floorMB = 0;     ///< LevelMemoryFloorMB of View/Render, 0 for its own
    /// The user's and the system's parameters as the helpers' own copies
    /// are written, made on that thread too
    std::string user;
    std::string system;
};

std::mutex& settingsLock()
{
    static std::mutex m;
    return m;
}

Settings& settings()
{
    static Settings s;
    return s;
}

/// Whether the copies are older than a change since (set on any thread
/// that changed a parameter, the application's)
std::atomic<bool> copiesStale {true};
std::atomic<bool> copyScheduled {false};
std::thread::id appThread;

bool onAppThread()
{
    return std::this_thread::get_id() == appThread;
}

std::string saved(const ParameterManager& manager)
{
    XERCES_CPP_NAMESPACE_QUALIFIER MemBufFormatTarget target;
    manager.SaveDocument(&target);
    return std::string(reinterpret_cast<const char*>(target.getRawBuffer()), target.getLen());
}

/// On the application's thread: the values above the copies
void readSettings()
{
    Settings read;
    // none with workers switched off (Enabled, the status bar's worker button)
    read.workers = App::WorkerParams::getEnabled() ? App::WorkerParams::getServiceWorkers() : 0;
    read.kept = App::WorkerParams::getServiceWorkersKept();
    read.idle = App::WorkerParams::getServiceIdleSeconds();
    read.command = App::WorkerParams::getCommand();
    read.floorMB = GetApplication()
                       .GetParameterGroupByPath("User parameter:BaseApp/Preferences/View/Render")
                       ->GetInt("LevelMemoryFloorMB", 0);
    std::lock_guard<std::mutex> lock(settingsLock());
    auto& s = settings();
    s.workers = read.workers;
    s.kept = read.kept;
    s.idle = read.idle;
    s.command = std::move(read.command);
    s.floorMB = read.floorMB;
}

/// On the application's thread: the copies made again, if a parameter
/// changed since
void readCopies()
{
    if (!copiesStale.exchange(false)) {
        return;
    }
    std::string user = saved(GetApplication().GetUserParameter());
    std::string system = saved(GetApplication().GetSystemParameter());
    std::lock_guard<std::mutex> lock(settingsLock());
    settings().user = std::move(user);
    settings().system = std::move(system);
}

/// The copies made again on the application's thread once its event loop
/// turns, once for any number of changes
void scheduleCopies()
{
    auto app = QCoreApplication::instance();
    if (!app || copyScheduled.exchange(true)) {
        return;
    }
    QTimer::singleShot(0, app, [] {
        copyScheduled = false;
        readCopies();
    });
}

Settings settingsNow()
{
    if (onAppThread()) {
        readCopies();
    }
    std::lock_guard<std::mutex> lock(settingsLock());
    return settings();
}

double now()
{
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

/// The console program the helpers run: the pool's own (WorkerPool.cpp's
/// workerProgram), Workers/Command if set
std::string program()
{
    std::string set;
    {
        std::lock_guard<std::mutex> lock(settingsLock());
        set = settings().command;
    }
    if (!set.empty()) {
        return set;
    }
    std::string exe = Application::Config()["ExeName"];
    if (exe.size() > 3 && exe.compare(exe.size() - 3, 3, "Cmd") == 0) {
        exe.resize(exe.size() - 3);
    }
    if (exe.empty()) {
        exe = "Thundereal";
    }
    std::string home = Application::getHomePath();
    if (!home.empty() && home.back() != '/' && home.back() != '\\') {
        home += '/';
    }
    for (const char* dir : {"bin/", "MacOS/", ""}) {
        for (const char* name : {"Cmd", "Cmd.exe"}) {
            std::string path = home + dir + exe + name;
            Base::FileInfo info(path);
            if (info.exists() && info.isFile()) {
                return path;
            }
        }
    }
    return {};
}

std::string randomToken()
{
    std::random_device rd;
    std::mt19937_64 gen((static_cast<std::uint64_t>(rd()) << 32) ^ rd());
    static const char hex[] = "0123456789abcdef";
    std::string token;
    for (int i = 0; i < 32; ++i) {
        token += hex[gen() & 15];
    }
    return token;
}

void put32(QByteArray& out, std::uint32_t v)
{
    const char bytes[4] = {static_cast<char>(v & 0xff), static_cast<char>((v >> 8) & 0xff),
                           static_cast<char>((v >> 16) & 0xff),
                           static_cast<char>((v >> 24) & 0xff)};
    out.append(bytes, 4);
}

std::uint32_t get32(const char* p)
{
    auto b = reinterpret_cast<const unsigned char*>(p);
    return static_cast<std::uint32_t>(b[0]) | (static_cast<std::uint32_t>(b[1]) << 8)
        | (static_cast<std::uint32_t>(b[2]) << 16) | (static_cast<std::uint32_t>(b[3]) << 24);
}

/// Why `size` bytes cannot go as a body, or nothing when they can: past
/// WorkerPool::messageMost(), which a test may lower (sec 80)
std::string tooBig(std::size_t size)
{
    if (size <= WorkerPool::messageMost()) {
        return {};
    }
    return std::to_string(size) + " bytes, more than a message carries";
}

/// A message: the header's length, the body's, the header (JSON), the
/// body. Nothing for one that does not fit -- a length narrowed to four
/// bytes would have the other end read the rest of it as messages
/// (docs/WorkerProcess.md sec 77) -- and send() fails on nothing.
QByteArray message(const json& header, const std::string& body = {})
{
    // Text that is not UTF-8 -- a console line with a path in the system's
    // encoding -- is sent with the bytes replaced, not thrown over
    const std::string head = header.dump(-1, ' ', false, json::error_handler_t::replace);
    const std::size_t most = WorkerPool::messageMost();
    if (head.size() > most || body.size() > most) {
        return {};
    }
    QByteArray out;
    out.reserve(static_cast<qsizetype>(8 + head.size() + body.size()));
    put32(out, static_cast<std::uint32_t>(head.size()));
    put32(out, static_cast<std::uint32_t>(body.size()));
    out.append(head.data(), static_cast<qsizetype>(head.size()));
    out.append(body.data(), static_cast<qsizetype>(body.size()));
    return out;
}

/// 1 a whole message taken off `buffer`, 0 not yet, -1 a broken one
int take(std::string& buffer, json& header, std::string& body)
{
    if (buffer.size() < 8) {
        return 0;
    }
    const std::size_t head = get32(buffer.data());
    const std::size_t size = get32(buffer.data() + 4);
    if (buffer.size() < 8 + head + size) {
        return 0;
    }
    header = json::parse(buffer.begin() + 8, buffer.begin() + 8 + static_cast<long>(head),
                         nullptr, false);
    body.assign(buffer, 8 + head, size);
    buffer.erase(0, 8 + head + size);
    if (buffer.empty() && buffer.capacity() > ServiceWorkers::HeldMost) {
        // A large message's room is let go once it is taken: erase() keeps
        // it, and the buffer of each helper, and its owner's here, held its
        // largest message for as long as it lived -- 19.4 MB here and 32.7
        // MB in the helper after one big model's compounds were meshed
        // (docs/WorkerProcess.md sec 91). The next large one grows it again
        std::string().swap(buffer);
    }
    return header.is_object() ? 1 : -1;
}

bool send(QLocalSocket& socket, const QByteArray& bytes)
{
    if (bytes.isEmpty() || socket.state() != QLocalSocket::ConnectedState) {
        return false;
    }
    if (socket.write(bytes) != bytes.size()) {
        return false;
    }
    while (socket.bytesToWrite() > 0) {
        if (!socket.waitForBytesWritten(1000)
            && socket.state() != QLocalSocket::ConnectedState) {
            return false;
        }
    }
    return true;
}

enum class Got
{
    Message,
    Broken,
    Gone,     ///< the other end closed
    Timeout,
};

/// The next message from `socket`, waited for until `deadline` (< 0: none)
Got receive(QLocalSocket& socket, std::string& buffer, json& header, std::string& body,
            double deadline, const std::function<bool()>& alive = {})
{
    for (;;) {
        QByteArray bytes = socket.readAll();
        buffer.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
        const int got = take(buffer, header, body);
        if (got > 0) {
            return Got::Message;
        }
        if (got < 0) {
            return Got::Broken;
        }
        if (socket.state() != QLocalSocket::ConnectedState && socket.bytesAvailable() == 0) {
            return Got::Gone;
        }
        if (alive && !alive()) {
            // Gone without its socket said closed yet: what it wrote is read
            socket.waitForReadyRead(50);
            bytes = socket.readAll();
            buffer.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
            return take(buffer, header, body) > 0 ? Got::Message : Got::Gone;
        }
        if (deadline >= 0 && now() > deadline) {
            return Got::Timeout;
        }
        socket.waitForReadyRead(100);
    }
}

// --- the helper's side

std::mutex& handlersLock()
{
    static std::mutex m;
    return m;
}

std::map<std::string, ServiceWorkers::Handler>& handlers()
{
    static std::map<std::string, ServiceWorkers::Handler> h;
    return h;
}

// --- a test's hook (register 839)

/// FC_SERVICE_TEST_OWNER_WARNING set (and not "0"): the first helper an
/// owner thread starts has the owner say two warnings through the console
/// and one through Qt first, and the first call met has its caller say one
/// once the call is over. What a test of the Python console observers needs:
/// lines from an owner thread while a caller holding the GIL waits on it,
/// and one from the caller after them. Read once; nothing when unset.
bool testOwnerWarning()
{
    static const bool on = [] {
        const char* v = std::getenv("FC_SERVICE_TEST_OWNER_WARNING");
        return v && *v && std::string(v) != "0";
    }();
    return on;
}

// --- the client's side

struct Call
{
    std::string kind;
    std::string module;
    std::string request;
    double timeout = 0;
    std::size_t reserve = 0;  ///< what it may take, before anything is known
    std::size_t grown = 0;    ///< what its helper took over it, as last seen
    bool beside = false;      ///< another was out at some time while it was
    ServiceWorkers::Reply reply;
    bool done = false;
};

class Service
{
public:
    static Service& instance()
    {
        // Never destroyed: a call can be made while the process exits
        static Service* s = new Service;
        return *s;
    }

    /// `mayWait`: whether the thread may stand until there is room; `whole`:
    /// made once more alone where it was ended beside others
    ServiceWorkers::Reply call(const std::string& kind, const std::string& module,
                               const std::string& request, double timeout, bool mayWait,
                               bool whole, std::size_t mayTake)
    {
        auto c = std::make_shared<Call>();
        c->reply.error = tooBig(request.size());
        if (!c->reply.error.empty()) {
            // Not given to a helper: one sent a request it cannot read the
            // end of would be ended for it
            c->reply.error = "the request is " + c->reply.error;
            return c->reply;
        }
        c->kind = kind;
        c->module = module;
        c->request = request;
        c->timeout = timeout;
        const double began = now();
        std::unique_lock<std::mutex> lock(m);
        if (stopping) {
            // No owner is started while stop() waits for those it took: one
            // would end at once and stand in `owners` as an idle one, for
            // the next call to wait on for ever
            c->reply.error = "the helpers were stopped";
            c->reply.stopped = true;
            return c->reply;
        }
        if (!prepared) {
            // The helpers' sockets need a Qt application, made only on the
            // main thread (docs/WorkerProcess.md sec 113): a first call on
            // another, with none yet, is met here and says so
            if (!Application::ensureCoreApplication()) {
                c->reply.error = Application::noCoreApplicationReason();
                return c->reply;
            }
            prepare(lock);
        }
        // What a request will take is not known before it is made. One of a
        // few faces takes next to nothing, and most are; how much a large one
        // can, its caller may know, and else only the looks at its helper say
        c->reserve = request.size() < LargeRequest ? SmallReserve : std::min(mayTake, LargeReserve);
        if (mayWait && !roomFor(*c)) {
            ++waitedForRoom;
            if (!waitUntil(lock, [&] { return roomFor(*c); })) {
                return stopped();
            }
        }
        make(lock, c, began);
        if (whole && c->reply.noMemory && c->beside) {
            // What it takes by itself is not known yet: the others had their
            // part of the memory. One such at a time, and no other that can
            // wait goes out beside it
            auto a = std::make_shared<Call>();
            a->kind = c->kind;
            a->module = c->module;
            a->request = std::move(c->request);
            a->timeout = timeout;
            a->reserve = c->reserve;
            if (!waitUntil(lock, [&] { return !alone; })) {
                return stopped();
            }
            alone = a.get();
            const bool free = waitUntil(lock, [&] { return out.empty(); });
            if (free) {
                ++madeAgain;
                make(lock, a, began);
            }
            alone = nullptr;
            done.notify_all();
            return free ? a->reply : stopped();
        }
        return c->reply;
    }

private:
    static ServiceWorkers::Reply stopped()
    {
        ServiceWorkers::Reply reply;
        reply.error = "the helpers were stopped";
        reply.stopped = true;
        return reply;
    }

    /// Under the lock, let go while it waits: false for a stop() meanwhile
    template<class Pred>
    bool waitUntil(std::unique_lock<std::mutex>& lock, Pred pred)
    {
        // Counted: a stop() can be over between two looks
        const long before = stops;
        while (!stopping && stops == before && !pred()) {
            done.wait_for(lock, std::chrono::milliseconds(200));
        }
        return !stopping && stops == before;
    }

    /// Under the lock, let go while it waits: `c`, asked for at `began`, given
    /// to a helper and answered
    void make(std::unique_lock<std::mutex>& lock, const std::shared_ptr<Call>& c, double began)
    {
        c->beside = !out.empty();
        for (auto& o : out) {
            o->beside = true;
        }
        out.push_back(c);
        queue.push_back(c);
        int idle = 0;
        for (auto& o : owners) {
            idle += o->busy ? 0 : 1;
        }
        const int limit = helperLimit();
        if (static_cast<int>(queue.size()) > idle && static_cast<int>(owners.size()) < limit) {
            startOwner();
        }
        callOwners();
        done.wait(lock, [&] { return c->done; });
        out.erase(std::find(out.begin(), out.end(), c));
        c->reply.seconds = now() - began;
        ++calls;
        seconds += c->reply.seconds;
        handler += c->reply.handler;
        died += c->reply.died ? 1 : 0;
    }

public:
    /// How many are kept, or how long an idle one stands, may be another: the
    /// waiting threads look again. A call wakes one of them only
    void settingsChanged()
    {
        std::lock_guard<std::mutex> lock(m);
        for (auto& o : owners) {
            o->wake.release();
        }
    }

    void stop()
    {
        std::vector<std::unique_ptr<Owner>> ending;
        {
            std::lock_guard<std::mutex> lock(m);
            stopping = true;
            ++stops;
            ending.swap(owners);
            for (auto& o : ending) {
                o->wake.release();
            }
        }
        // Each ends its call first: one in a call, or starting its helper,
        // sees `stopping` within a moment and ends the helper (run(),
        // start()). Waited for to its end: a thread still running is not
        // deleted, which Qt ends the process for
        for (auto& o : ending) {
            if (o->thread) {
                o->thread->wait();
                delete o->thread;
            }
        }
        std::lock_guard<std::mutex> lock(m);
        stopping = false;
        startFailedAt = 0;
        // The logs are kept where a helper died: the error names them
        if (prepared && died == 0 && !root.empty()) {
            std::error_code ec;
            std::filesystem::remove_all(std::filesystem::u8path(root), ec);
            prepared = false;
        }
        // Calls made while stopping are told so (owners were taken)
        for (auto& c : queue) {
            c->reply.error = "the helpers were stopped";
            c->reply.stopped = true;
            c->done = true;
        }
        queue.clear();
        done.notify_all();
    }

    /** How many helpers at most: ServiceWorkers of Preferences/Workers, or
     * with 0, its default, one for each thread the machine runs at once, 2
     * at least. Two were the most for a load's pre-mesh, which made a
     * document's meshes 3.3 times slower than on this process's threads
     * (docs/WorkerProcess.md sec 71): the threads it posts to each block
     * in call() for one of the two
     */
    static int helperLimit()
    {
        long set = 0;
        {
            std::lock_guard<std::mutex> lock(settingsLock());
            set = settings().workers;
        }
        if (set > 0) {
            return static_cast<int>(set);
        }
        return std::max(2, QThread::idealThreadCount());
    }

    /// The helpers kept however long they are idle: ServiceWorkersKept (2);
    /// one past them ends its process once idle for ServiceIdleSeconds (30)
    static int helpersKept()
    {
        std::lock_guard<std::mutex> lock(settingsLock());
        return static_cast<int>(std::max(0L, settings().kept));
    }

    static double idleSeconds()
    {
        std::lock_guard<std::mutex> lock(settingsLock());
        return std::max(0.0, settings().idle);
    }

    std::size_t held()
    {
        std::lock_guard<std::mutex> lock(m);
        std::size_t all = 0;
        for (auto& o : owners) {
            all += o->held;
        }
        return all;
    }

    ServiceWorkers::Info info()
    {
        std::lock_guard<std::mutex> lock(m);
        ServiceWorkers::Info i;
        i.limit = helperLimit();
        i.idleEnded = idleEnded;
        for (auto& o : owners) {
            if (o->pid > 0) {
                ++i.helpers;
                i.pids.push_back(o->pid);
            }
        }
        i.spawned = spawned;
        i.calls = calls;
        i.died = died;
        i.seconds = seconds;
        i.handler = handler;
        i.sent = sent;
        i.received = received;
        i.directory = root;
        i.memoryEnded = memoryEnded;
        i.waited = waitedForRoom;
        i.again = madeAgain;
        i.most = most;
        return i;
    }

    /** The bytes to be had over the floor, 0 for none; `available` what there
     * is in all, -1 for not known, when everything has room.
     *
     * FC_TEST_HELPER_ROOM_MB, a test's seam, has the helpers -- and nothing
     * else -- live in a machine with that much free: only ever less than
     * there is. Looked at each time, so that a test can change it.
     */
    std::size_t room(std::size_t floor, std::size_t helpers, bool* known = nullptr) const
    {
        std::size_t available = Base::availableMemory();
        if (const char* env = std::getenv("FC_TEST_HELPER_ROOM_MB")) {
            const std::size_t all = static_cast<std::size_t>(std::atol(env)) << 20;
            const std::size_t left = all > helpers ? all - helpers : 1;
            available = available ? std::min(available, left) : left;
        }
        if (known) {
            *known = available != 0;
        }
        return available > floor ? available - floor : 0;
    }

    /// The memory kept free: LevelMemoryFloorMB, or with 0, its default, a
    /// sixteenth of the machine's and 512 MB at least
    static std::size_t memoryFloor()
    {
        long set = 0;
        {
            std::lock_guard<std::mutex> lock(settingsLock());
            set = settings().floorMB;
        }
        if (set > 0) {
            return static_cast<std::size_t>(set) << 20;
        }
        return std::max(std::size_t(512) << 20, Base::totalMemory() / 16);
    }

    std::size_t roomNow()
    {
        std::lock_guard<std::mutex> lock(m);
        return room(memoryFloor(), helpersHold());
    }

private:
    struct Owner
    {
        QThread* thread = nullptr;
        bool busy = false;
        QSemaphore wake;      ///< released for a call queued, or stop
        bool called = false;  ///< released for a call, not yet awake
        long pid = 0;
        int number = 0;
        std::size_t held = 0;  ///< its helper's receive buffer's room, after a call
        std::shared_ptr<Call> call;  ///< the one its helper makes
        std::size_t size = 0;        ///< what its helper holds, as last seen
        std::size_t before = 0;      ///< what it held as the call began
        bool overMemory = false;     ///< to be ended, its call with no memory
    };

    /// Under the lock: what the helpers hold, as last seen
    std::size_t helpersHold() const
    {
        std::size_t all = 0;
        for (auto& o : owners) {
            all += o->size;
        }
        return all;
    }

    /// Under the lock: whether `c` can go to a helper beside those that are
    /// out, each of which may still take what is left of its reserve. The only
    /// one always can: how much it takes is seen as it grows, and nothing
    /// would ever make the room for it
    bool roomFor(const Call& c) const
    {
        if (alone && alone != &c) {
            return false;
        }
        // Nor is it asked where the last look, not long ago, saw plenty: a
        // load makes thousands of calls
        if (out.empty() || (plenty && now() < nextLook)) {
            return true;
        }
        bool known = false;
        const std::size_t have = room(memoryFloor(), helpersHold(), &known);
        if (!known) {
            return true;
        }
        std::size_t promised = c.reserve;
        for (auto& o : out) {
            promised += o->reserve > o->grown ? o->reserve - o->grown : 0;
        }
        return have >= promised;
    }

    /** Look at the memory, from any owner's thread with a call out: under the
     * floor, the helper that grew the most over its call is to be ended.
     *
     * Sooner again the less there is over the floor: one mesh was measured to
     * take up to 0.6 GB a second, and there can be several. A helper is
     * ended by its own thread, which sees it within a tenth of a second; no
     * other is chosen until it has gone and there was another look.
     */
    void look()
    {
        std::lock_guard<std::mutex> lock(m);
        const double at = now();
        if (at < nextLook) {
            return;
        }
        for (auto& o : owners) {
            if (o->overMemory) {
                return;
            }
        }
        std::size_t all = 0;
        std::size_t grown = 0;
        Owner* largest = nullptr;
        Owner* byItself = nullptr;
        for (auto& o : owners) {
            o->size = o->pid ? Base::processMemory(o->pid) : 0;
            all += o->size;
            if (!o->call) {
                continue;
            }
            o->call->grown = o->size > o->before ? o->size - o->before : 0;
            grown += o->call->grown;
            if (o->call.get() == alone) {
                byItself = o.get();
                continue;
            }
            if (!largest || o->call->grown > largest->call->grown) {
                largest = o.get();
            }
        }
        // The one that is to have the memory to itself goes last, before one
        // that came beside it all the same only where that has next to none
        if (byItself && (!largest || largest->call->grown < SmallReserve)) {
            largest = byItself;
        }
        most = std::max(most, all);
        const std::size_t floor = memoryFloor();
        bool known = false;
        const std::size_t have = room(floor, all, &known);
        constexpr double Fastest = 4.0 * (std::size_t(1) << 30);
        nextLook = at + std::clamp(static_cast<double>(have) / Fastest, 0.05, 1.0);
        plenty = have > std::size_t(QThread::idealThreadCount()) * LargeReserve;
        if (!known || !largest) {
            return;
        }
        if (have > 0 && !(have < floor && Base::memoryPressure() >= 2)) {
            return;
        }
        // Another program has it: ending these would give nothing back
        if (grown < std::min(std::size_t(256) << 20, floor / 2)) {
            return;
        }
        largest->overMemory = true;
    }

    /// Under the lock: the directory and the configuration the helpers read
    void prepare(std::unique_lock<std::mutex>&)
    {
        prepared = true;
        // Its own, made here: not one found there, and those of processes
        // gone removed by whether they run, not by their age -- one a day
        // old may be a session's still (docs/WorkerProcess.md sec 76)
        root = WorkerPool::privateDirectory("ThunderealService", "helpers");
        // Their own copies, a helper saving its parameters at its exit must
        // not write over this process's: written from what the application's
        // thread made of them, as this is a call's thread, any (sec 77)
        if (!root.empty()) {
            const Settings have = settingsNow();
            if (have.user.empty()) {
                FC_WARN("the helpers' parameters were not copied yet; they start with none");
            }
            auto write = [this](const char* name, const std::string& text) {
                if (text.empty()) {
                    return;
                }
                Base::FileInfo fi(root + "/" + name);
                Base::ofstream out(fi, std::ios::out | std::ios::binary | std::ios::trunc);
                out.write(text.data(), static_cast<std::streamsize>(text.size()));
            };
            write("user.cfg", have.user);
            write("system.cfg", have.system);
        }
        // Once: prepared again after a stop(), it would be told to stop
        // once more for each
        static bool connected = false;
        if (auto app = connected ? nullptr : QCoreApplication::instance()) {
            connected = true;
            QObject::connect(app, &QCoreApplication::aboutToQuit, [] {
                Service::instance().stop();
            });
        }
    }

    /// Under the lock: as many waiting threads are woken as there are calls
    /// queued and none awake for, those with a running helper first. Woken
    /// all, for every call, they went back to sleep but for one: a load of
    /// 2400 shapes woke them thousands of times for nothing (register 1402).
    /// One that is not waiting looks at the queue by itself before it does.
    void callOwners()
    {
        std::size_t awake = 0;
        for (auto& o : owners) {
            awake += o->called ? 1 : 0;
        }
        for (const bool running : {true, false}) {
            for (auto& o : owners) {
                if (awake >= queue.size()) {
                    return;
                }
                if (!o->busy && !o->called && (o->pid != 0) == running) {
                    o->called = true;
                    ++awake;
                    o->wake.release();
                }
            }
        }
    }

    /// Under the lock, let go while it waits: until `wanted`, or false after
    /// the seconds `most()` says, for ever below 0; asked again each time it
    /// is woken, as a setting may have changed (settingsChanged()). By the
    /// steady clock: where libstdc++ is built without pthread_cond_clockwait,
    /// as conda-forge's is, std::condition_variable waits until a time of
    /// day, and a helper idle while the clock is set back is kept as much
    /// longer.
    template<class Most, class Pred>
    static bool waitCalled(Owner& me, std::unique_lock<std::mutex>& lock, Most most, Pred wanted)
    {
        const double began = now();
        while (!wanted()) {
            int left = -1;
            if (const double seconds = most(); seconds >= 0) {
                left = static_cast<int>(
                    std::ceil(std::clamp(began + seconds - now(), 0., 1.e6) * 1000));
                if (left == 0) {
                    return false;
                }
            }
            lock.unlock();
            me.wake.tryAcquire(1, left);
            lock.lock();
        }
        return true;
    }

    void startOwner()
    {
        auto o = std::make_unique<Owner>();
        o->number = static_cast<int>(owners.size());
        Owner* raw = o.get();
        o->thread = QThread::create([this, raw] { run(*raw); });
        owners.push_back(std::move(o));
        raw->thread->start();
    }

    struct Helper
    {
        std::unique_ptr<QLocalServer> server;
        std::unique_ptr<QProcess> process;
        std::unique_ptr<QLocalSocket> socket;
        std::string buffer;
        std::string log;
        std::set<std::string> kinds;  ///< imported for
    };

    bool start(Owner& me, Helper& h, std::string& why)
    {
        const std::string exe = program();
        if (exe.empty()) {
            why = "no console program found to run the helpers";
            return false;
        }
        if (root.empty()) {
            why = "no directory could be made for the helpers in " + Application::getTempPath();
            return false;
        }
        if (testOwnerWarning()) {
            static std::atomic<bool> said {false};
            if (!said.exchange(true)) {
                Base::Console().Warning("ServiceWorkers test hook: the owner's warning 1 of 2\n");
                Base::Console().Warning("ServiceWorkers test hook: the owner's warning 2 of 2\n");
                qWarning("ServiceWorkers test hook: the owner's Qt warning");
            }
        }
        std::string token = randomToken();
        int number = 0;
        {
            std::lock_guard<std::mutex> lock(m);
            number = spawned++;
        }
        h = Helper();
        h.server = std::make_unique<QLocalServer>();
        h.server->setSocketOptions(QLocalServer::UserAccessOption);
        // In the sockets' own folder, by its path, where what processes that
        // are gone left is swept once a process (LocalSockets::directory(),
        // docs/WorkerProcess.md sec 89)
        std::string path;
        if (!LocalSockets::serverName(LocalSockets::Kind::Service,
                                      static_cast<long>(QCoreApplication::applicationPid()),
                                      number,
                                      token,
                                      path,
                                      why)) {
            // said once by the mesh service, which then meshes here
            why = "cannot listen for a helper: " + why;
            return false;
        }
        const QString name = QString::fromStdString(path);
        QLocalServer::removeServer(name);
        if (!h.server->listen(name)) {
            why = "cannot listen for a helper: "
                + LocalSockets::cannotListen(path, h.server->errorString().toStdString());
            return false;
        }
        h.log = root + "/helper" + std::to_string(number) + ".log";
        h.process = std::make_unique<QProcess>();
        QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
        env.insert(QString::fromLatin1(ServerVariable), h.server->fullServerName());
        env.insert(QString::fromLatin1(TokenVariable), QString::fromStdString(token));
        h.process->setProcessEnvironment(env);
        h.process->setProcessChannelMode(QProcess::MergedChannels);
        h.process->setStandardOutputFile(QString::fromStdString(h.log));
        h.process->setStandardInputFile(QProcess::nullDevice());
        QStringList args;
        args << QStringLiteral("-u") << QString::fromStdString(root + "/user.cfg")
             << QStringLiteral("-s") << QString::fromStdString(root + "/system.cfg")
             << QStringLiteral("-c") << QStringLiteral("import FreeCAD; FreeCAD._serveService()");
        Base::inheritOnlyOwnHandles(*h.process);
        h.process->start(QString::fromStdString(exe), args);
        if (!h.process->waitForStarted(10000)) {
            why = "cannot start " + exe;
            return false;
        }
        Base::endWithThisProgram(*h.process);
        const double deadline = now() + 60;
        while (!h.server->hasPendingConnections()) {
            if (stopping) {
                h.process->kill();
                h.process->waitForFinished(2000);
                why = "the helpers were stopped";
                return false;
            }
            // Asked: without an event loop here its end is seen no other way
            if (h.process->state() == QProcess::NotRunning || h.process->waitForFinished(0)) {
                why = "the helper ended before it connected; its log: " + h.log;
                return false;
            }
            if (now() > deadline) {
                h.process->kill();
                h.process->waitForFinished(2000);
                why = "the helper did not connect in 60 s; its log: " + h.log;
                return false;
            }
            h.server->waitForNewConnection(100);
        }
        h.socket.reset(h.server->nextPendingConnection());
        h.socket->setParent(nullptr);
        json header;
        std::string body;
        if (receive(*h.socket, h.buffer, header, body, now() + 10) != Got::Message
            || header.value("token", "") != token) {
            h.process->kill();
            h.process->waitForFinished(2000);
            why = "the helper did not say who it is";
            return false;
        }
        // Met and known: the server has done its work. Its socket's file
        // goes with it (Qt unlinks it on close), so a crash or a kill from
        // here on leaves none in the temporary folder. The accepted
        // connection is the helper's, parentless (above), and outlives it;
        // on Windows the server is a named pipe, the same
        h.server->close();
        h.server.reset();
        std::lock_guard<std::mutex> lock(m);
        me.pid = static_cast<long>(h.process->processId());
        return true;
    }

    /// How a helper that is gone ended, and what its log says of a crash
    std::string howEnded(Helper& h)
    {
        std::string how;
        if (h.process) {
            if (h.process->state() != QProcess::NotRunning) {
                h.process->waitForFinished(2000);
            }
            if (h.process->state() != QProcess::NotRunning) {
                how = "did not end";
            }
            else if (h.process->exitStatus() == QProcess::CrashExit) {
                how = "crashed";
            }
            else {
                how = "exited with code " + std::to_string(h.process->exitCode());
            }
        }
        // read() takes what the log says, not where it is
        std::string said;
        {
            Base::ifstream in(Base::FileInfo(h.log), std::ios::in | std::ios::binary);
            if (in) {
                std::ostringstream all;
                all << in.rdbuf();
                said = all.str();
            }
        }
        WorkerCrash::Report report = WorkerCrash::read(said);
        if (report.found) {
            how += " (" + WorkerCrash::what(report) + ")";
            FC_ERR("a helper crashed; its log: " << h.log << "\n" << WorkerCrash::text(report));
        }
        return how;
    }

    /// Whether a helper that is gone, and that nothing here ended, was ended
    /// by a SIGKILL: no crash of its own ends it so. It is how the system
    /// takes memory back
    static bool killedFromOutside(const Helper& h)
    {
#ifdef FC_OS_WIN32
        (void)h;
        return false;
#else
        return h.process && h.process->state() == QProcess::NotRunning
            && h.process->exitStatus() == QProcess::CrashExit && h.process->exitCode() == SIGKILL;
#endif
    }

    void finish(Owner& me, const Helper& h, const std::shared_ptr<Call>& c)
    {
        std::lock_guard<std::mutex> lock(m);
        c->done = true;
        me.busy = false;
        me.call.reset();
        me.overMemory = false;
        if (me.pid == 0) {
            me.size = 0;
        }
        if (c->reply.noMemory) {
            // Its helper has gone: what it had to itself
            c->reply.room = room(memoryFloor(), helpersHold());
        }
        me.held = h.buffer.capacity();
        done.notify_all();
    }

    void run(Owner& me)
    {
        Helper h;
        for (;;) {
            std::shared_ptr<Call> c;
            {
                std::unique_lock<std::mutex> lock(m);
                // A thread whose helper is not running takes a call only
                // when no running helper is free: a free one takes it with
                // no start. Every thread was woken for every call, and the
                // first awake took it -- after an idle spell most were ones
                // whose helper had ended, and a burst of calls one at a time
                // started a helper each (a worker's put-in: 22 starts, 37 of
                // its 40 s of meshing; docs/WorkerProcess.md sec 100). A
                // helper that died idle still counts as running here: its
                // thread takes the call and starts it again, as before
                auto warmFree = [&] {
                    for (auto& o : owners) {
                        if (o.get() != &me && o->pid != 0 && !o->busy) {
                            return true;
                        }
                    }
                    return false;
                };
                auto wanted = [&] {
                    me.called = false;
                    return stopping || (!queue.empty() && (h.socket || !warmFree()));
                };
                // One past those kept: its process ends once idle long
                // enough, and is started again by the next call that finds
                // the others busy
                auto most = [&] {
                    return h.socket && me.number >= helpersKept() ? idleSeconds() : -1.;
                };
                if (!waitCalled(me, lock, most, wanted)) {
                    // Not running from here on, for the others' count, and
                    // counted as ended idle at the same moment, before its
                    // process is ended outside the lock; and not one to be
                    // called while it waits for that
                    me.pid = 0;
                    me.held = 0;
                    ++idleEnded;
                    me.busy = true;
                    lock.unlock();
                    end(h);
                    h = Helper();
                    lock.lock();
                    me.busy = false;
                    continue;
                }
                if (stopping) {
                    break;
                }
                c = queue.front();
                queue.pop_front();
                me.busy = true;
                // The others waited while this one was free: with calls
                // left they look again, a thread with no helper starting
                // one now that none is free
                if (!queue.empty()) {
                    callOwners();
                }
            }
            const double began = now();
            // A helper that ended while idle -- killed, or crashed between
            // calls -- is started again for this call, not sent it: its
            // socket may still read as connected, and the call would be
            // taken for one that killed it and left unmeshed. Free running
            // helpers take calls first (sec 100), so one dead idle helper
            // would otherwise meet every call one at a time
            if (h.process
                && (h.process->state() == QProcess::NotRunning
                    || h.process->waitForFinished(0))) {
                end(h);
                h = Helper();
                std::lock_guard<std::mutex> lock(m);
                me.pid = 0;
            }
            if (!h.socket || h.socket->state() != QLocalSocket::ConnectedState) {
                std::string why;
                bool tried = false;
                {
                    // One that could not be started a moment ago is not
                    // waited for again by every call of a load: each would
                    // stand for as long as the first before it is made here
                    std::lock_guard<std::mutex> lock(m);
                    if (startFailedAt > 0 && now() - startFailedAt < StartAgainAfter) {
                        why = startFailedWhy;
                    }
                    else {
                        tried = true;
                    }
                }
                if (!tried || !start(me, h, why)) {
                    c->reply.error = why;
                    h = Helper();
                    {
                        std::lock_guard<std::mutex> lock(m);
                        me.pid = 0;
                        // A start stopped by stop(): see Reply::stopped
                        c->reply.stopped = stopping;
                        if (tried && !stopping) {
                            startFailedAt = now();
                            startFailedWhy = why;
                        }
                    }
                    finish(me, h, c);
                    continue;
                }
                {
                    std::lock_guard<std::mutex> lock(m);
                    startFailedAt = 0;
                }
                c->reply.started = now() - began;
            }
            {
                const std::size_t holds = Base::processMemory(me.pid);
                std::lock_guard<std::mutex> lock(m);
                me.size = me.before = holds;
                me.call = c;
            }
            json head {{"kind", c->kind}, {"module", c->module}};
            const QByteArray bytes = message(head, c->request);
            {
                std::lock_guard<std::mutex> lock(m);
                sent += static_cast<std::size_t>(bytes.size());
            }
            json header;
            std::string body;
            Got got = Got::Gone;
            if (send(*h.socket, bytes)) {
                QProcess* process = h.process.get();
                got = receive(*h.socket, h.buffer, header, body,
                              c->timeout > 0 ? now() + c->timeout : -1,
                              [this, process, &me] {
                                  look();
                                  {
                                      std::lock_guard<std::mutex> lock(m);
                                      if (me.overMemory) {
                                          return false;
                                      }
                                  }
                                  // Not waited for past a stop(); and asked,
                                  // as its end is seen no other way here
                                  return !stopping && process->state() != QProcess::NotRunning
                                      && !process->waitForFinished(0);
                              });
            }
            if (got != Got::Message && stopping) {
                // Stopped in the middle of it: not the call's doing
                h.process->kill();
                c->reply.error = "the helpers were stopped";
                c->reply.stopped = true;
                finish(me, h, c);
                break;
            }
            bool over = false;
            {
                std::lock_guard<std::mutex> lock(m);
                over = me.overMemory && got != Got::Message;
                memoryEnded += over ? 1 : 0;
            }
            if (over) {
                // Told apart from one that died: ended here, for the
                // machine's sake
                h.process->kill();
                h.process->waitForFinished(5000);
                char text[96];
                std::snprintf(text, sizeof(text), "the helper was ended at %.0f MB, making ",
                              static_cast<double>(me.size) / (1 << 20));
                c->reply.error = text + c->kind;
                c->reply.noMemory = true;
                h = Helper();
                std::lock_guard<std::mutex> lock(m);
                me.pid = 0;
            }
            else if (got == Got::Message) {
                c->reply.ok = header.value("ok", false);
                c->reply.error = header.value("error", "");
                c->reply.handler = header.value("seconds", 0.0);
                c->reply.noMemory = header.value("noMemory", false);
                c->reply.body = std::move(body);
                std::lock_guard<std::mutex> lock(m);
                received += c->reply.body.size();
            }
            if (got == Got::Message && c->reply.noMemory) {
                // Ended, for the memory it still holds of what it tried
                h.process->kill();
                h.process->waitForFinished(2000);
                h = Helper();
                std::lock_guard<std::mutex> lock(m);
                me.pid = 0;
            }
            else if (got != Got::Message && !over) {
                if (got == Got::Timeout || got == Got::Broken) {
                    h.process->kill();
                }
                c->reply.died = true;
                c->reply.error = (got == Got::Timeout
                                      ? "the helper ran past " + std::to_string(int(c->timeout))
                                          + " s and was ended"
                                      : "the helper " + howEnded(h))
                    + " making " + c->kind;
                if (got == Got::Gone && killedFromOutside(h)) {
                    c->reply.died = false;
                    c->reply.noMemory = true;
                }
                h = Helper();
                std::lock_guard<std::mutex> lock(m);
                me.pid = 0;
            }
            finish(me, h, c);
        }
        end(h);  // told to stop
    }

    /// `h`'s process ended: it ends when its socket closes
    static void end(Helper& h)
    {
        if (h.socket) {
            h.socket->disconnectFromServer();
        }
        if (h.process && !h.process->waitForFinished(3000)) {
            h.process->kill();
            h.process->waitForFinished(2000);
        }
    }

    std::mutex m;
    std::condition_variable done;  ///< a call answered
    std::deque<std::shared_ptr<Call>> queue;
    /// Those queued or with a helper, for what they may still take
    std::vector<std::shared_ptr<Call>> out;
    /// A request from this size on is a large one: some 85 faces, at 770
    /// bytes a face of a plate with holes, or a shape that has a mesh
    static constexpr std::size_t LargeRequest = std::size_t(64) << 10;
    static constexpr std::size_t SmallReserve = ServiceWorkers::SmallReserve;
    static constexpr std::size_t LargeReserve = ServiceWorkers::LargeReserve;
    double nextLook = 0;
    bool plenty = false;  ///< room for a large call on every thread, at the last look
    std::size_t most = 0;
    long memoryEnded = 0;
    long waitedForRoom = 0;
    long madeAgain = 0;
    /// The one made once more by itself: under the lock, and only compared
    const Call* alone = nullptr;
    long stops = 0;
    std::vector<std::unique_ptr<Owner>> owners;
    /// Read by an owner in a call too, outside the lock
    std::atomic<bool> stopping {false};
    bool prepared = false;
    /// When a helper last could not be started, and why: not tried again
    /// for StartAgainAfter seconds
    static constexpr double StartAgainAfter = 30;
    double startFailedAt = 0;
    std::string startFailedWhy;
    std::string root;
    int spawned = 0;
    long idleEnded = 0;
    long calls = 0;
    long died = 0;
    double seconds = 0;
    double handler = 0;
    std::size_t sent = 0;
    std::size_t received = 0;
};

}  // namespace

void ServiceWorkers::registerKind(const std::string& kind, Handler handler)
{
    std::lock_guard<std::mutex> lock(handlersLock());
    handlers()[kind] = std::move(handler);
}

ServiceWorkers::Reply ServiceWorkers::call(const std::string& kind, const std::string& module,
                                           const std::string& request, double timeoutSeconds,
                                           Need need, std::size_t mayTake)
{
    ServiceWorkers::Reply reply;
    {
        // Not Python's while the call is made and waited for (register 839):
        // the owner thread that meets it, or anything it waits on, never has
        // to wait for this thread's GIL. Let go out here, around the whole
        // call: taken back inside it, the GIL would come back with the
        // service's mutex held, which a GIL holder entering call() waits for.
        std::unique_ptr<Base::PyGILStateRelease> unlocked;
        if (Py_IsInitialized() && PyGILState_Check()) {
            unlocked = std::make_unique<Base::PyGILStateRelease>();
        }
        // Nor does one that came with it wait for room, or the application's
        // thread: the window would stand for as long. What must be whole
        // waits: the thread stands for all of it in any case
        const bool whole = need == Need::Whole;
        const bool mayWait = whole || (!unlocked && !onAppThread());
        reply = Service::instance().call(kind, module, request, timeoutSeconds, mayWait, whole,
                                         mayTake);
    }
    if (testOwnerWarning()) {
        static std::atomic<bool> said {false};
        if (!said.exchange(true)) {
            Base::Console().Warning("ServiceWorkers test hook: the caller's warning, its call met\n");
        }
    }
    return reply;
}

namespace
{
std::atomic<bool> forAnExport {false};
}

bool ServiceWorkers::ready()
{
    return QCoreApplication::instance() && (!WorkerPool::serving() || forAnExport);
}

void ServiceWorkers::setForAnExport(bool on)
{
    forAnExport = on;
    if (!on && WorkerPool::serving()) {
        Service::instance().stop();
    }
}

ServiceWorkers::Info ServiceWorkers::info()
{
    return Service::instance().info();
}

void ServiceWorkers::init()
{
    appThread = std::this_thread::get_id();
    readSettings();
    copiesStale = true;
    if (QCoreApplication::instance()) {
        readCopies();
    }
    else {
        // The GUI's QApplication is made after this: the copies are made as
        // it is, here still. Left to the event loop, a load that meshes
        // before the loop first turns would start the helpers with none
        qAddPreRoutine([] {
            if (onAppThread()) {
                readCopies();
            }
        });
    }
    static fastsignals::scoped_connection changed;
    static fastsignals::scoped_connection workersChanged;
    // On the thread that changed it: the application's, the one that may
    // read the groups. The helpers copy every group, keys of no table
    // included, so any change makes the copies stale -- on the user
    // parameter's signal, safe as it reads no generated getter; the helpers' own
    // settings are read again through their class's signal, which comes after
    // its values are current -- the user parameter's signal comes before
    // (docs/ParamThreads.md sec 5)
    changed = GetApplication().GetUserParameter().signalParamChanged.connect(
        [](ParameterGrp*, ParameterGrp::ParamType, const char* name, const char*) {
            if (!onAppThread()) {
                return;
            }
            if (name && std::string(name) == "LevelMemoryFloorMB") {
                readSettings();
            }
            copiesStale = true;
            scheduleCopies();
        });
    workersChanged = WorkerParams::signalParamChanged().connect([](const char*) {
        if (onAppThread()) {
            readSettings();
            Service::instance().settingsChanged();
        }
    });
}

std::size_t ServiceWorkers::room()
{
    return Service::instance().roomNow();
}

std::size_t ServiceWorkers::held()
{
    return Service::instance().held();
}

void ServiceWorkers::stop()
{
    Service::instance().stop();
}

int ServiceWorkers::serve()
{
    WorkerPool::endWithTheParent();
    WorkerCrash::install();
#ifdef __linux__
    // Should the kernel run out of memory all the same, it takes this process
    // before the program and what else the user runs
    if (std::FILE* f = std::fopen("/proc/self/oom_score_adj", "w")) {
        std::fputs("500", f);
        std::fclose(f);
    }
#endif
    Application::ensureCoreApplication();
    const QByteArray server = qgetenv(ServerVariable);
    const QByteArray token = qgetenv(TokenVariable);
    if (server.isEmpty()) {
        Base::Console().Error("_serveService: not started as a helper\n");
        return 2;
    }
    QLocalSocket socket;
    socket.connectToServer(QString::fromUtf8(server));
    if (!socket.waitForConnected(10000)) {
        Base::Console().Error("_serveService: cannot connect\n");
        return 2;
    }
    json hello {{"type", "hello"},
                {"token", token.toStdString()},
                {"pid", QCoreApplication::applicationPid()}};
    if (!send(socket, message(hello))) {
        return 2;
    }
    std::string buffer;
    std::set<std::string> imported;
    for (;;) {
        json header;
        std::string body;
        const Got got = receive(socket, buffer, header, body, -1);
        if (got != Got::Message) {
            return got == Got::Gone ? 0 : 3;
        }
        const std::string kind = header.value("kind", "");
        const std::string module = header.value("module", "");
        Handler handler;
        {
            std::lock_guard<std::mutex> lock(handlersLock());
            auto it = handlers().find(kind);
            if (it != handlers().end()) {
                handler = it->second;
            }
        }
        if (!handler && !module.empty() && imported.insert(module).second) {
            try {
                Base::Interpreter().runString(("import " + module).c_str());
            }
            catch (Base::Exception& e) {
                e.ReportException();
            }
            std::lock_guard<std::mutex> lock(handlersLock());
            auto it = handlers().find(kind);
            if (it != handlers().end()) {
                handler = it->second;
            }
        }
        json reply {{"ok", false}};
        std::string out;
        const double began = now();
        if (!handler) {
            reply["error"] = "no handler of " + kind;
        }
        else {
            WorkerCrash::setAt(kind);
            std::string error;
            try {
                reply["ok"] = handler(body, out, error);
            }
            catch (Base::MemoryException& e) {
                error = e.what();
                reply["noMemory"] = true;
            }
            catch (Base::Exception& e) {
                error = e.what();
            }
            catch (std::bad_alloc&) {
                error = "not enough memory";
                reply["noMemory"] = true;
            }
            catch (std::exception& e) {
                error = e.what();
            }
            catch (...) {
                error = "unknown exception";
            }
            WorkerCrash::setAt({});
            if (!error.empty()) {
                reply["error"] = error;
            }
        }
        if (!tooBig(out.size()).empty()) {
            // Said instead of sent: the call ends with why, the helper
            // goes on
            reply["ok"] = false;
            reply["error"] = "the reply is " + tooBig(out.size());
            out.clear();
            out.shrink_to_fit();
        }
        reply["seconds"] = now() - began;
        if (!send(socket, message(reply, out))) {
            return 0;
        }
    }
}
