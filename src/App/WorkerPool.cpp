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

// Worker processes (docs/WorkerProcess.md sec 2, 7). The pool listens on a
// local socket of its own; each worker is a ThunderealCmd running
// freecad.worker.serve(), which connects to it and says who it is. Every
// message either way is
//
//   u32 header length, u32 body length (little endian), the header -- a
//   JSON object, its "type" saying what it is -- and the body
//
// The pool says:   setup {document, proxies, ids,      open the copy, or
//                         store, version, blobs,       move to a newer one
//                         from, fromSeq, toSeq,        (sec 4); settings:
//                         settings}                    the pool's, for one
//                                                      taken standing (sec 69)
//                  job {job, kind, inputs, module, out}
//                  ids {first, count}                  the answer to ids
//                  quit
// A worker says:   hello {token, pid}
//                  ready {resident, moved, seconds, lacks} | unfit {error}
//                  ids                                 more string ids, in
//                                                      a job (sec 15)
//                  result {job, ok, unfit, error, output, seconds, resident}
//                  progress {job, done, of}            its own sequence's
//                                                      count, for the bar
//                                                      (sec 104); job 0 for
//                                                      its open
//
// What a worker prints goes to its log in the pool's directory -- one taken
// standing, the standby's (sec 69) -- and is read only for a crash's report.

#include "PreCompiled.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <condition_variable>
#include <deque>
#include <filesystem>
#include <map>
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
#include <QStringList>
#include <QThread>
#include <QThreadPool>
#include <QTimer>

#include <mutex>

#include <nlohmann/json.hpp>

#if defined(__APPLE__)
# include <mach/mach.h>
# include <pthread.h>
# include <sys/sysctl.h>
# include <unistd.h>
#elif defined(_WIN32)
# include <windows.h>
# include <psapi.h>
#else
# include <pthread.h>
# include <unistd.h>
#endif

#include <CXX/Extensions.hxx>

#include <Base/Console.h>
#include <Base/CrashLog.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>
#include <Base/Interpreter.h>
#include <Base/NumberSigns.h>
#include <Base/Parameter.h>
#include <Base/PyWrapParseTupleAndKeywords.h>
#include <Base/Sequencer.h>
#include <Base/Tools.h>

#include "Animation.h"
#include "Application.h"
#include "CacheSweep.h"
#include "Document.h"
#include "DocumentObject.h"
#include "DocumentObjectPy.h"
#include "ExpressionEvaluator.h"
#include "ExportSet.h"
#include "ExpressionSecurityRuntime.h"
#include "SandboxParams.h"
#include "SandboxSettings.h"
#ifdef FC_EXPR_IMAGE_HOST
#include "ExpressionImageHost.h"
#endif
#include "FileBlobManager.h"
#include "FileHistory.h"
#include "PropertyLinks.h"
#include "PropertyPythonObject.h"
#include "ShuttingDown.h"
#include "WorkerCrash.h"
#include "WorkerRecompute.h"
#include "StringHasher.h"
#include "LogMoveKeep.h"
#include "TransactionLog.h"
#include "TransactionStore.h"
#include "TransactionValue.h"
#include "LocalSockets.h"
#include "WorkerPool.h"
#include "WriteScope.h"
#include <App/WorkerParams.h>
#include <Base/ChildProcess.h>
#include <Base/SystemMemory.h>

FC_LOG_LEVEL_INIT("Workers", true, true)

using namespace App;
using json = nlohmann::json;

fastsignals::signal<void(const WorkerPool&)> WorkerPool::signalChanged;
fastsignals::signal<void(const std::string&)> WorkerPool::signalUnavailable;
const char* const WorkerPool::NotAnEdit = "the document changed under it, by no edit";

bool WorkerPool::isDesignChanged(const std::string& reason)
{
    return reason.rfind("the design changed", 0) == 0;
}

std::string WorkerPool::designChangedBy(const DocumentObject* obj, const Property* prop,
                                        const char* what)
{
    std::string text = "the design changed: ";
    text += obj && obj->getNameInDocument() ? obj->getNameInDocument() : "?";
    if (prop) {
        text += '.';
        text += prop->getName() ? prop->getName() : "?";
    }
    text += ' ';
    text += what;
    return text;
}

namespace
{
/// Whether a link of `obj` that recomputes it answers `moved`
bool anyRunningLink(const DocumentObject& obj, bool (*moved)(const PropertyLinkBase&))
{
    std::vector<Property*> props;
    obj.getPropertyList(props);
    for (auto prop : props) {
        if (prop->testStatus(Property::Output) || prop->testStatus(Property::PropOutput)
            || prop->testStatus(Property::NoRecompute)
            || prop->testStatus(Property::PropNoRecompute)) {
            continue;
        }
        if (prop->isDerivedFrom<PropertyLinkBase>()
            && moved(*static_cast<const PropertyLinkBase*>(prop))) {
            return true;
        }
    }
    return false;
}
}  // namespace

bool WorkerPool::runsByALink(const DocumentObject& obj)
{
    return anyRunningLink(obj, [](const PropertyLinkBase& link) { return link.isTouched(); });
}

bool WorkerPool::runsByAWrite(const DocumentObject& obj)
{
    return anyRunningLink(obj, [](const PropertyLinkBase& link) { return link.readsWritten(); });
}

bool WorkerPool::anyRunsByALink(const Document& doc)
{
    for (auto obj : doc.getObjects()) {
        if (!obj->isPreview() && runsByALink(*obj)) {
            return true;
        }
    }
    return false;
}

namespace
{

constexpr const char* ServerVariable = "THUNDEREAL_WORKER_SERVER";
constexpr const char* TokenVariable = "THUNDEREAL_WORKER_TOKEN";

double now()
{
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

/// Percent of the machine's memory in use, 100 * (1 - available / total),
/// or -1 when not known
double memoryUse()
{
    const std::size_t total = Base::totalMemory();
    const std::size_t available = Base::availableMemory();
    if (!total || !available || available > total) {
        return -1;
    }
    return 100.0 * (1.0 - static_cast<double>(available) / static_cast<double>(total));
}

/** Whether a document's last idle worker may keep its copy open past
 * IdleSeconds (docs/WorkerProcess.md sec 70), by Preferences/Workers:
 * KeepOpen on; the machine's memory in use below KeepOpenMemoryUse percent;
 * the system's pressure below KeepOpenPressure (1 low, 2 critical, 0 not
 * asked). `why` says which failed
 */
bool keepOpenAllowed(std::string* why = nullptr)
{
    // Workers off: none kept, its copy with it (Preferences/Workers: Enabled)
    if (!WorkerPool::supported(why)) {
        return false;
    }
    if (!App::WorkerParams::getKeepOpen()) {
        if (why) {
            *why = "KeepOpen is off";
        }
        return false;
    }
    // None idle is asked for: one kept before that was set goes too
    if (App::WorkerParams::getIdleSeconds() <= 0) {
        if (why) {
            *why = "IdleSeconds is 0";
        }
        return false;
    }
    const double most = App::WorkerParams::getKeepOpenMemoryUse();
    const double use = memoryUse();
    if (use >= 0 && use >= most) {
        if (why) {
            char text[96];
            std::snprintf(text, sizeof(text), "memory in use %.1f %% >= KeepOpenMemoryUse %.1f %%",
                          use, most);
            *why = text;
        }
        return false;
    }
    const long at = App::WorkerParams::getKeepOpenPressure();
    const int level = Base::memoryPressure();
    if (at > 0 && level >= at) {
        if (why) {
            *why = std::string("the system says its memory is ")
                + (level >= 2 ? "critically low" : "low");
        }
        return false;
    }
    return true;
}

/// The console program beside this one: ThunderealCmd, or what Command of
/// Preferences/Workers names
std::string workerProgram()
{
    std::string set = App::WorkerParams::getCommand();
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

/// How long an idle worker stays: IdleSeconds of Preferences/Workers, none
/// with workers off (Enabled), so one whose job ends then goes at once
double idleSeconds()
{
    return WorkerPool::supported() ? App::WorkerParams::getIdleSeconds() : 0.0;
}

int workerLimit()
{
    long setting = App::WorkerParams::getWorkers();
    if (setting < 0) {
        return std::clamp(static_cast<int>(std::thread::hardware_concurrency()) - 1, 1, 8);
    }
    return static_cast<int>(std::min<long>(setting, 64));
}

/// Whether nothing but this pool's own waits takes in its connections:
/// with an event loop running, its server takes them itself, and taking one
/// here first leaves the server's notifier to block in accept() for one
/// that is not there
/// Seconds of a setting as a timer's interval: one set past what an int
/// of milliseconds holds (1e9 for "never") is a long time, not an overflow
int timerMs(double seconds)
{
    return static_cast<int>(std::min(std::max(seconds, 0.0), 1.0e6) * 1000);
}

bool noEventLoop()
{
    return QThread::currentThread()->loopLevel() == 0;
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

/// The most a message's header, or its body, can be: each length is four
/// bytes on the wire
constexpr std::size_t MessageMost = 0xffffffffu;

}  // namespace

double WorkerPool::readySeconds()
{
    return App::WorkerParams::getReadySeconds();
}

std::size_t WorkerPool::messageMost()
{
    // A test's seam (docs/WorkerProcess.md sec 80): 4 GiB is half of the
    // memory of the smallest box these run on, so the refusals are tested
    // at a size it sets.  Only ever lower; read each time, as a test sets
    // it after the start, and the workers and helpers it starts inherit it
    if (const char* most = std::getenv("FC_WORKER_MESSAGE_MOST")) {
        char* end = nullptr;
        const unsigned long long n = std::strtoull(most, &end, 10);
        if (end != most && n > 0 && n < MessageMost) {
            return static_cast<std::size_t>(n);
        }
    }
    return MessageMost;
}

std::string WorkerPool::tooBig(std::size_t header, std::size_t body)
{
    const std::size_t most = messageMost();
    if (header <= most && body <= most) {
        return {};
    }
    return std::to_string(header) + " + " + std::to_string(body)
        + " bytes, more than a message carries";
}

namespace
{

/// A message, or nothing for one that does not fit: a length narrowed to
/// four bytes would have the other end read the rest of it as messages
/// (docs/WorkerProcess.md sec 77). send() fails on nothing.  `why`, when
/// given, takes the reason and nothing is logged: the caller tells it
QByteArray message(const json& header, const std::string& body = std::string(),
                   std::string* why = nullptr)
{
    // Text that is not UTF-8 -- a console line with a path in the system's
    // encoding -- is sent with the bytes replaced, not thrown over
    const std::string text = header.dump(-1, ' ', false, json::error_handler_t::replace);
    std::string big = WorkerPool::tooBig(text.size(), body.size());
    if (!big.empty()) {
        if (why) {
            *why = std::move(big);
        }
        else {
            FC_ERR("a message of " << big << "; not sent");
        }
        return {};
    }
    QByteArray out;
    out.reserve(static_cast<qsizetype>(8 + text.size() + body.size()));
    put32(out, static_cast<std::uint32_t>(text.size()));
    put32(out, static_cast<std::uint32_t>(body.size()));
    out.append(text.data(), static_cast<qsizetype>(text.size()));
    out.append(body.data(), static_cast<qsizetype>(body.size()));
    return out;
}

/// One whole message off the front of `buffer`: 1 taken, 0 not all there
/// yet, -1 not a message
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
    return header.is_object() ? 1 : -1;
}

/// What a connection not told apart yet says, read with nothing taken for
/// granted: a key of another type would throw from value(), in a socket's
/// slot, and anything of this user can connect
std::string saidText(const json& header, const char* key)
{
    auto it = header.find(key);
    return it != header.end() && it->is_string() ? it->get<std::string>() : std::string();
}

long saidLong(const json& header, const char* key)
{
    auto it = header.find(key);
    return it != header.end() && it->is_number_integer() ? it->get<long>() : 0L;
}

/// Whether what a connection not told apart yet has sent announces more
/// than a hello is: not gathered, however much it says is coming
bool saysTooMuch(const std::string& buffer)
{
    return buffer.size() >= 8
        && std::uint64_t(get32(buffer.data())) + get32(buffer.data() + 4) > 65536;
}

/// Out now: with an event loop a socket writes when the loop next runs,
/// and a job waited for inside an evaluation would wait for a worker
/// never told it
bool send(QLocalSocket& socket, const QByteArray& bytes)
{
    if (socket.state() != QLocalSocket::ConnectedState) {
        return false;
    }
    if (bytes.isEmpty() || socket.write(bytes) != bytes.size()) {
        return false;
    }
    // Not waited for past a moment: the other end may be in a job, or in
    // a recompute of its own, and reads when that is over. What is left
    // stays with the socket, which writes it in its next wait, here or for
    // something to read, and with the event loop. A write that stood for
    // 2 s used to count as the other end gone, which ended a worker in a
    // long job that was sent a large setup (docs/WorkerProcess.md sec 76)
    QElapsedTimer waited;
    waited.start();
    while (socket.bytesToWrite() > 0) {
        if (!socket.waitForBytesWritten(50)
            && socket.state() != QLocalSocket::ConnectedState) {
            return false;
        }
        if (waited.elapsed() >= 250) {
            break;
        }
    }
    return true;
}

bool send(QLocalSocket& socket, const json& header)
{
    return send(socket, message(header));
}

/// What send() left with the socket, out before it is closed
void flush(QLocalSocket& socket, int ms)
{
    QElapsedTimer waited;
    waited.start();
    while (socket.bytesToWrite() > 0 && socket.state() == QLocalSocket::ConnectedState
           && waited.elapsed() < ms) {
        socket.waitForBytesWritten(100);
    }
}

/// What a worker says through the Console, sent to its pool as it is said
/// (docs/WorkerProcess.md sec 27); what it prints still goes to its log.
/// Said on another thread, it waits for the next said on the worker's own,
/// or for the job's result: the socket is that thread's
class Relay: public Base::ILogger
{
public:
    explicit Relay(QLocalSocket& socket)
        : socket(socket)
        , main(std::this_thread::get_id())
    {
        bLog = false;  // unless the pool asks for them
    }
    void SendLog(const std::string& notifier,
                 const std::string& msg,
                 Base::LogStyle level,
                 Base::IntendedRecipient recipient,
                 Base::ContentType content) override
    {
        json m {{"type", "log"},
                {"level", static_cast<int>(level)},
                {"recipient", static_cast<int>(recipient)},
                {"content", static_cast<int>(content)},
                {"notifier", notifier},
                {"text", msg}};
        if (std::this_thread::get_id() != main) {
            std::lock_guard<std::mutex> lock(mutex);
            if (queued.size() < 1000) {
                queued.push_back(std::move(m));
            }
            return;
        }
        if (sending) {
            return;  // what sending says of itself
        }
        sending = true;
        flushQueued();
        send(socket, m);
        sending = false;
    }
    /// What other threads said: on the worker's own thread
    void flush()
    {
        if (!sending) {
            sending = true;
            flushQueued();
            sending = false;
        }
    }
    const char* Name() override
    {
        return "WorkerRelay";
    }

private:
    void flushQueued()
    {
        std::vector<json> list;
        {
            std::lock_guard<std::mutex> lock(mutex);
            list.swap(queued);
        }
        for (auto& m : list) {
            send(socket, m);
        }
    }
    QLocalSocket& socket;
    const std::thread::id main;
    std::mutex mutex;
    std::vector<json> queued;
    bool sending = false;
};

template<Base::LogStyle S, Base::IntendedRecipient R>
void showAs(Base::ContentType content, const std::string& notifier, const std::string& text)
{
    switch (content) {
        case Base::ContentType::Translated:
            Base::Console().sendMsg<S, R, Base::ContentType::Translated>(notifier, text);
            break;
        case Base::ContentType::Untranslatable:
            Base::Console().sendMsg<S, R, Base::ContentType::Untranslatable>(notifier, text);
            break;
        default:
            Base::Console().sendMsg<S, R, Base::ContentType::Untranslated>(notifier, text);
            break;
    }
}

template<Base::LogStyle S>
void showAs(const WorkerPool::Message& m, const std::string& notifier)
{
    switch (m.recipient) {
        case Base::IntendedRecipient::User:
            showAs<S, Base::IntendedRecipient::User>(m.content, notifier, m.text);
            break;
        case Base::IntendedRecipient::Developer:
            showAs<S, Base::IntendedRecipient::Developer>(m.content, notifier, m.text);
            break;
        default:
            showAs<S, Base::IntendedRecipient::All>(m.content, notifier, m.text);
            break;
    }
}

/// A message as a worker sent it; false for what is not one
bool readMessage(const json& header, int worker, WorkerPool::Message& m)
{
    const int level = header.value("level", -1);
    const int recipient = header.value("recipient", 0);
    const int content = header.value("content", 0);
    if (level < static_cast<int>(Base::LogStyle::Warning)
        || level > static_cast<int>(Base::LogStyle::Notification) || recipient < 0
        || recipient > static_cast<int>(Base::IntendedRecipient::Developer) || content < 0
        || content > static_cast<int>(Base::ContentType::Untranslatable)) {
        return false;
    }
    m.level = static_cast<Base::LogStyle>(level);
    m.recipient = static_cast<Base::IntendedRecipient>(recipient);
    m.content = static_cast<Base::ContentType>(content);
    m.notifier = header.value("notifier", std::string());
    m.text = header.value("text", std::string());
    m.worker = worker;
    return true;
}

/// The most of a job's messages kept: a worker saying more is said to
const std::size_t MostMessages = 500;

std::map<std::string, WorkerPool::Handler>& kinds()
{
    static std::map<std::string, WorkerPool::Handler> map;
    return map;
}

std::map<const Document*, std::unique_ptr<WorkerPool>>& pools()
{
    static std::map<const Document*, std::unique_ptr<WorkerPool>> map;
    return map;
}

/// The results of the jobs Python submitted, kept until asked for
std::map<const WorkerPool*, std::map<WorkerPool::JobId, WorkerPool::Result>>& keptResults()
{
    static std::map<const WorkerPool*, std::map<WorkerPool::JobId, WorkerPool::Result>> map;
    return map;
}

std::string randomToken()
{
    std::random_device device;
    std::mt19937_64 gen((static_cast<std::uint64_t>(device()) << 32) ^ device()
                        ^ static_cast<std::uint64_t>(now() * 1e9));
    char text[33];
    std::snprintf(text, sizeof(text), "%016llx%016llx",
                  static_cast<unsigned long long>(gen()), static_cast<unsigned long long>(gen()));
    return text;
}

/// Directories of privateDirectory()'s naming, `<kind>-<pid>-...`, whose
/// process no longer runs: what a process that crashed left behind, a
/// document's whole copy among it
void sweepPrivateDirectories(const std::string& base)
{
    namespace fs = std::filesystem;
    std::error_code ec;
    for (const auto& entry : fs::directory_iterator(fs::u8path(base), ec)) {
        const std::string name = entry.path().filename().string();
        for (const char* kind : {"Workers-", "ThunderealService-"}) {
            const std::size_t at = std::strlen(kind);
            if (name.compare(0, at, kind) != 0) {
                continue;
            }
            std::size_t end = at;
            while (end < name.size() && name[end] >= '0' && name[end] <= '9') {
                ++end;
            }
            if (end == at || end - at > 10) {
                continue;
            }
            std::error_code ignored;
            if (CacheSweep::processGone(std::stoll(name.substr(at, end - at)))
                && entry.is_directory(ignored) && !entry.is_symlink(ignored)) {
                fs::remove_all(entry.path(), ignored);
            }
        }
    }
}

/** A directory of the workers' removed, as far as it goes. A failed delete
 * never reaches the caller: that is often a socket's read in the event loop,
 * where an exception ends the program (docs/WorkerProcess.md sec 108). What
 * stays is said once a session and left to the cleanup at the pool's end, or
 * to the next session's sweep (sweepPrivateDirectories())
 */
void removeTree(const std::string& path)
{
    if (path.empty()) {
        return;
    }
    std::string why;
    try {
        Base::FileInfo info(path);
        if (!info.exists() || info.deleteDirectoryRecursive() || !info.exists()) {
            return;
        }
    }
    catch (const Base::Exception& e) {
        why = e.what();
    }
    catch (const std::exception& e) {
        why = e.what();
    }
    static std::atomic<bool> said {false};
    if (!said.exchange(true)) {
        FC_WARN("cannot remove " << path << (why.empty() ? std::string() : ": " + why)
                                 << " -- left for the cleanup at the end");
    }
    else {
        FC_LOG("cannot remove " << path << (why.empty() ? std::string() : ": " + why));
    }
}

/** What an ended worker leaves in the user cache: the transient directory of
 * its copy of the document and the one of its reader of this process's
 * store (FileHistory::openReader), each named after its pid. A worker that
 * quits removes them as it closes; one killed -- every worker as its
 * document closes, or the pool stops -- does not, and they were never
 * removed (docs/WorkerProcess.md sec 48)
 */
void removeLeftovers(long pid)
{
    if (pid <= 0) {
        return;
    }
    const std::string cache = Application::getUserCachePath();
    const std::string exe = Application::getExecutableName();
    const std::string tail = "_" + std::to_string(pid);
    for (auto& entry : Base::FileInfo(cache).getDirectoryContent()) {
        const std::string name = entry.fileName();
        const bool ours = name.rfind(exe + "_Doc_", 0) == 0 || name.rfind(exe + "_Reader_", 0) == 0;
        if (ours && name.size() > tail.size()
            && name.compare(name.size() - tail.size(), tail.size(), tail) == 0 && entry.isDir()) {
            removeTree(entry.filePath());
        }
    }
}

/** A worker started ahead of need, no document's yet (docs/WorkerProcess.md
 * sec 69): started, its sandbox guest booting or up, waiting to be told
 * what to open. A pool that needs a worker takes it rather than start one,
 * and one more is started for the next once that worker is ready. One for
 * the whole process: the pools take turns at it.
 *
 * It was started with the settings as they were then; a pool taking it
 * brings it to the pool's (the setup's "settings"). What a worker reads as
 * it starts -- Preferences/Workers (BootSandbox), the sandbox's
 * Preferences/Expression -- is not brought along: a change there retires it.
 */
class Standby
{
public:
    static Standby& instance()
    {
        // Its process ended at exit (stop()), the object never destroyed
        if (!slot()) {
            slot() = new Standby();
        }
        return *slot();
    }
    /// The one standing ended, if there ever was one
    static void stopAny()
    {
        if (slot()) {
            slot()->stop();
        }
    }

    struct Taken
    {
        std::unique_ptr<QProcess> process;
        std::unique_ptr<QLocalSocket> socket;
        std::string buffer;  ///< what it said after its hello, not yet read
        long pid = 0;
        std::string log;
    };

    /// One started, if none stands and Standby of Preferences/Workers wants one
    void want(const std::string& exe)
    {
        if (App::isShuttingDown() || exe.empty()) {
            return;
        }
        if (stale || (process && process->state() == QProcess::NotRunning)) {
            retire();
        }
        if (process || !App::WorkerParams::getStandby() || !WorkerPool::supported()) {
            return;
        }
        start(exe);
    }

    /// The one standing, if `exe` started it, it runs and it said who it is
    bool handOver(const std::string& exe, Taken& taken)
    {
        if (!process) {
            return false;
        }
        if (stale || exe != program || process->state() == QProcess::NotRunning
            || !App::WorkerParams::getStandby()) {
            retire();
            return false;
        }
        settle(noEventLoop() ? 5000 : 0);
        if (!socket || socket->state() != QLocalSocket::ConnectedState) {
            // Not connected yet with an event loop to take it: it stays for
            // the next. Without one it had its seconds
            if (noEventLoop()) {
                retire();
            }
            return false;
        }
        QObject::disconnect(process.get(), nullptr, &context, nullptr);
        QObject::disconnect(socket.get(), nullptr, &context, nullptr);
        taken.process = std::move(process);
        taken.socket = std::move(socket);
        taken.buffer = std::move(buffer);
        taken.pid = pid;
        taken.log = log;
        buffer.clear();
        pid = 0;
        ++handedOver;
        return true;
    }

    /// The one standing ended, its directory gone unless KeepJob says not
    void stop()
    {
        retire();
        strangers.clear();
        said.clear();
        server.reset();
        if (!dir.empty() && !App::WorkerParams::getKeepJob()) {
            removeTree(dir);
        }
        dir.clear();
    }

    long started = 0;
    long handedOver = 0;
    long retired = 0;
    long standing() const
    {
        return process && process->state() != QProcess::NotRunning ? pid : 0;
    }
    bool connected() const
    {
        return socket && socket->state() == QLocalSocket::ConnectedState;
    }
    /// Its connection and hello taken in, as far as they came
    void look()
    {
        settle(0);
    }

private:
    static Standby*& slot()
    {
        static Standby* one = nullptr;
        return one;
    }

    Standby()
    {
        // What a worker reads as it starts, changed -- any key of the two
        // groups, those of no table included: this one read otherwise. On
        // the user parameter's signal, which comes before the generated
        // classes are current (docs/ParamThreads.md sec 5): safe here, as
        // this only marks the worker stale and reads no generated getter
        changed = GetApplication().GetUserParameter().signalParamChanged.connect(
            [this](ParameterGrp* grp, ParameterGrp::ParamType, const char*, const char*) {
                if (!process || !grp) {
                    return;
                }
                const std::string path = grp->GetPath();
                if (path.find("BaseApp/Preferences/Workers") != std::string::npos
                    || path.find("BaseApp/Preferences/Expression") != std::string::npos) {
                    stale = true;
                }
            });
        // Workers switched off: the one standing goes now, not at the next
        // want(). Through the class's signal, which comes after its values
        // are current -- supported() reads them (docs/ParamThreads.md sec 5)
        offWatch = WorkerParams::signalParamChanged().connect([this](const char*) {
            if (process && !WorkerPool::supported()) {
                retire();
            }
        });
        if (auto app = QCoreApplication::instance()) {
            QObject::connect(app, &QCoreApplication::aboutToQuit, &context, [this] { stop(); });
        }
    }

    bool listen()
    {
        if (server && server->isListening()) {
            return true;
        }
        // A socket wants a Qt application, made only on the main thread
        // (docs/WorkerProcess.md sec 113)
        if (!Application::ensureCoreApplication()) {
            return false;
        }
        server = std::make_unique<QLocalServer>();
        server->setSocketOptions(QLocalServer::UserAccessOption);
        token = randomToken();
        // In the sockets' own folder, by its path (docs/WorkerProcess.md sec 89)
        std::string path;
        std::string why;
        if (!LocalSockets::serverName(LocalSockets::Kind::Standby,
                                      static_cast<long>(QCoreApplication::applicationPid()),
                                      0,
                                      token,
                                      path,
                                      why)) {
            LocalSockets::sayCannotListen(LocalSockets::Kind::Standby, why);
            server.reset();
            return false;
        }
        const QString name = QString::fromStdString(path);
        QLocalServer::removeServer(name);
        if (!server->listen(name)) {
            LocalSockets::sayCannotListen(
                LocalSockets::Kind::Standby,
                LocalSockets::cannotListen(path, server->errorString().toStdString()));
            server.reset();
            return false;
        }
        QObject::connect(server.get(), &QLocalServer::newConnection, &context, [this]() {
            accept();
        });
        return true;
    }

    void start(const std::string& exe)
    {
        if (!listen()) {
            return;
        }
        if (dir.empty()) {
            dir = WorkerPool::privateDirectory("Workers", "standby");
            if (dir.empty()) {
                return;
            }
        }
        ++serial;
        const std::string n = std::to_string(serial);
        // Its own copy of the settings, as a pool's worker has (takeCopy())
        const std::string user = dir + "/user" + n + ".cfg";
        const std::string system = dir + "/system" + n + ".cfg";
        GetApplication().GetUserParameter().SaveDocument(user.c_str());
        GetApplication().GetSystemParameter().SaveDocument(system.c_str());
        log = dir + "/worker" + n + ".log";
        auto proc = std::make_unique<QProcess>();
        QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
        env.insert(QString::fromLatin1(ServerVariable), server->fullServerName());
        env.insert(QString::fromLatin1(TokenVariable), QString::fromStdString(token));
        proc->setProcessEnvironment(env);
        proc->setProcessChannelMode(QProcess::MergedChannels);
        proc->setStandardOutputFile(QString::fromStdString(log));
        proc->setStandardInputFile(QProcess::nullDevice());
        QStringList args;
        args << QStringLiteral("-u") << QString::fromStdString(user) << QStringLiteral("-s")
             << QString::fromStdString(system) << QStringLiteral("-c")
             << QStringLiteral("from freecad import worker; worker.serve()");
        Base::inheritOnlyOwnHandles(*proc);
        proc->start(QString::fromStdString(exe), args);
        if (!proc->waitForStarted(10000)) {
            FC_LOG("cannot start a standing worker: " << exe);
            return;
        }
        Base::endWithThisProgram(*proc);
        program = exe;
        pid = static_cast<long>(proc->processId());
        stale = false;
        process = std::move(proc);
        ++started;
    }

    /// Its connection taken, and its hello read, as far as they came; for
    /// up to `ms` without an event loop
    void settle(int ms)
    {
        QElapsedTimer timer;
        timer.start();
        do {
            if (!server) {
                return;
            }
            if (noEventLoop()) {
                server->waitForNewConnection(ms > 0 ? 20 : 0);
            }
            accept();
            std::vector<QLocalSocket*> list;
            for (auto& s : strangers) {
                list.push_back(s.get());
            }
            for (QLocalSocket* s : list) {
                if (!socket && (s->waitForReadyRead(ms > 0 ? 20 : 0) || s->bytesAvailable() > 0)) {
                    hello(s);
                }
            }
        } while (!socket && ms > 0 && timer.elapsed() < ms && process
                 && process->state() != QProcess::NotRunning);
    }

    void accept()
    {
        while (server && server->hasPendingConnections()) {
            QLocalSocket* s = server->nextPendingConnection();
            if (!s) {
                break;
            }
            s->setParent(nullptr);
            strangers.emplace_back(s);
            QObject::connect(s, &QLocalSocket::readyRead, &context, [this, s]() { hello(s); });
        }
    }

    /// `s` said who it is: the one standing, or a stranger, closed
    void hello(QLocalSocket* s)
    {
        auto it = std::find_if(strangers.begin(), strangers.end(),
                               [s](auto& one) { return one.get() == s; });
        if (it == strangers.end()) {
            return;
        }
        QByteArray bytes = s->readAll();
        std::string& got = said[s];
        got.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
        json header;
        std::string body;
        const int n = saysTooMuch(got) ? -1 : take(got, header, body);
        if (n == 0) {
            return;
        }
        std::unique_ptr<QLocalSocket> held = std::move(*it);
        strangers.erase(it);
        std::string rest = std::move(got);
        said.erase(s);
        QObject::disconnect(held.get(), nullptr, &context, nullptr);
        if (n > 0 && saidText(header, "type") == "hello" && saidText(header, "token") == token
            && process && saidLong(header, "pid") == pid && !socket) {
            socket = std::move(held);
            buffer = std::move(rest);
            return;
        }
        FC_WARN("a connection to the standing worker's socket that is not it, closed");
        held->abort();
        gone.push_back(std::move(held));  // not deleted inside its own signal
    }

    /// The one standing ended, whatever state it is in
    void retire()
    {
        gone.clear();
        if (socket) {
            QObject::disconnect(socket.get(), nullptr, &context, nullptr);
            socket->abort();
            socket.reset();
        }
        if (process) {
            QObject::disconnect(process.get(), nullptr, &context, nullptr);
            if (process->state() != QProcess::NotRunning) {
                process->kill();
                process->waitForFinished(2000);
                ++retired;
            }
            if (process->state() == QProcess::NotRunning) {
                removeLeftovers(pid);
            }
            process.reset();
        }
        buffer.clear();
        pid = 0;
        stale = false;
    }

    QObject context;
    std::unique_ptr<QLocalServer> server;
    std::string token;
    std::string dir;
    std::string program;
    std::unique_ptr<QProcess> process;
    std::unique_ptr<QLocalSocket> socket;  ///< its own, once it said who it is
    std::vector<std::unique_ptr<QLocalSocket>> strangers;
    std::vector<std::unique_ptr<QLocalSocket>> gone;
    std::map<const QLocalSocket*, std::string> said;
    std::string buffer;
    std::string log;
    long pid = 0;
    int serial = 0;
    bool stale = false;
    fastsignals::scoped_connection changed;
    fastsignals::scoped_connection offWatch;
};

/** The parameters of `to` made those of `from`: values changed, added and
 * removed one by one, so that an observer is told of each that differs and
 * of none that does not (a standing worker taken by a pool, sec 69)
 */
void syncParameters(ParameterGrp& to, ParameterGrp& from)
{
    using Type = ParameterGrp::ParamType;
    // A text's value is its element's text, which GetAttributeMap() does not
    // read (it reads a Value attribute only the other types have)
    auto values = [](ParameterGrp& grp, Type type) {
        return type == Type::FCText ? grp.GetASCIIMap() : grp.GetAttributeMap(type);
    };
    for (Type type : {Type::FCText, Type::FCBool, Type::FCInt, Type::FCUInt, Type::FCFloat}) {
        std::map<std::string, std::string> want;
        for (auto& [name, value] : values(from, type)) {
            want[name] = value;
        }
        for (auto& [name, value] : values(to, type)) {
            if (!want.count(name)) {
                to.RemoveAttribute(type, name.c_str());
            }
        }
        for (auto& [name, value] : want) {
            to.SetAttribute(type, name.c_str(), value.c_str());
        }
    }
    std::set<std::string> groups;
    for (auto& grp : from.GetGroups()) {
        groups.insert(grp->GetGroupName());
    }
    for (auto& grp : to.GetGroups()) {
        if (!groups.count(grp->GetGroupName())) {
            to.RemoveGrp(grp->GetGroupName());
        }
    }
    for (auto& grp : from.GetGroups()) {
        syncParameters(*to.GetGroup(grp->GetGroupName()), *grp);
    }
}

/// Where a copy's time goes, part by part (Info::copyPhases)
struct PhaseClock
{
    std::vector<std::pair<std::string, double>> phases;
    double began = now();
    double last = began;
    void mark(const char* name)
    {
        const double t = now();
        phases.emplace_back(name, t - last);
        last = t;
    }
};

/** The one thread the files of a copy made in the background are written on
 * (docs/WorkerProcess.md sec 105): its own and named, never the global
 * QThreadPool, which a drawing's projections can fill. Made on first use and
 * ended at the process's end, as the log's own thread is
 * (TransactionLogCore::stopWorker): the job running is told (ending()) and
 * waited for a bounded time; what is still queued is not run. It says
 * nothing through the Console -- what goes wrong is the copy's `failure`,
 * said on the GUI thread -- so it never waits for the GIL a waiter for it
 * might hold.
 */
class CopyThread
{
public:
    static CopyThread& instance()
    {
        static CopyThread* thread = []() {
            auto made = new CopyThread;
            std::atexit([]() { instance().stop(); });
            return made;
        }();
        return *thread;
    }

    /// False once the process is ending: `job` is not run, and left as it
    /// was, for the caller to let go of where it may
    bool post(std::function<void()>&& job)
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (stopping) {
                return false;
            }
            jobs.push_back(std::move(job));
        }
        wake.notify_one();
        return true;
    }

    /// The process is ending: a job running gives up at its next look
    static bool ending()
    {
        return endingNow().load();
    }

private:
    CopyThread()
    {
        worker = std::thread([this]() {
            nameThisThread();
            run();
        });
    }

    static std::atomic<bool>& endingNow()
    {
        static std::atomic<bool> flag {false};
        return flag;
    }

    static void nameThisThread()
    {
#if defined(FC_OS_WIN32)
        SetThreadDescription(GetCurrentThread(), L"FC workers copy");
#elif defined(FC_OS_MACOSX)
        pthread_setname_np("FC workers copy");
#elif defined(FC_OS_LINUX)
        pthread_setname_np(pthread_self(), "FC workers copy");
#endif
    }

    void run()
    {
        for (;;) {
            std::function<void()> job;
            {
                std::unique_lock<std::mutex> lock(mutex);
                wake.wait(lock, [this]() { return stopping || !jobs.empty(); });
                if (stopping) {
                    finished = true;
                    ended.notify_all();
                    return;
                }
                job = std::move(jobs.front());
                jobs.pop_front();
            }
            try {
                job();
            }
            catch (...) {
                // each job catches its own: nothing to say it with here
            }
        }
    }

    void stop()
    {
        endingNow() = true;
#ifdef FC_OS_WIN32
        // Windows ends every other thread before the exit handlers of a DLL
        // run: this one is gone, perhaps holding its lock, or going as soon as
        // the disk is done with what it was writing (register 1611)
        WaitForSingleObject(static_cast<HANDLE>(worker.native_handle()), 5000);
        worker.detach();
#else
        std::unique_lock<std::mutex> lock(mutex);
        stopping = true;
        // What is still queued is left as it is: each is a copy whose pool,
        // and blob handles, may be gone by now
        new std::deque<std::function<void()>>(std::move(jobs));
        jobs.clear();
        wake.notify_one();
        bool done = false;
        {
            std::unique_ptr<Base::PyGILStateRelease> unlocked;
            if (Py_IsInitialized() && PyGILState_Check()) {
                unlocked = std::make_unique<Base::PyGILStateRelease>();
            }
            done = ended.wait_for(lock, std::chrono::seconds(5), [this]() { return finished; });
            lock.unlock();
        }
        if (done) {
            worker.join();
        }
        else {
            worker.detach();
        }
#endif
    }

    std::thread worker;
    std::mutex mutex;
    std::condition_variable wake;
    std::condition_variable ended;
    std::deque<std::function<void()>> jobs;
    bool stopping = false;
    bool finished = false;
};

/// `f` run with `m` locked, on the GUI thread, without holding the GIL while
/// it waits for `m`: the thread holding it may want the GIL (sec 105). `f`
/// must not touch Python
template<class F>
void lockedFreeOfGil(std::mutex& m, F&& f)
{
    std::unique_lock<std::mutex> lock(m, std::try_to_lock);
    if (lock) {
        f();
        return;
    }
    std::unique_ptr<Base::PyGILStateRelease> unlocked;
    if (Py_IsInitialized() && PyGILState_Check()) {
        unlocked = std::make_unique<Base::PyGILStateRelease>();
    }
    lock.lock();
    f();
    lock.unlock();
}

/** What lets the log's thread and the copy thread touch a pool's things --
 * the document's blob manager, the pool's directory, the pool itself by a
 * queued call -- for a copy being made in the background. They hold
 * `mutex` around every such use and look at `alive` first; the GUI thread
 * clears `alive` under it when the copy is let go of or the pool goes, and
 * from then on neither touches them. `mutex` is held only for a look, a link
 * and a rename, never while a blob is read or written: a let go of never
 * waits for that. `writing` is held by the copy thread for each blob put
 * out, and waited for only by the pool's end, before its directory goes.
 */
struct CopyToken
{
    std::mutex mutex;
    std::mutex writing;
    bool alive = true;
    QObject* context = nullptr;  ///< the pool's, for the queued calls
    void* owner = nullptr;       ///< the pool's Private
};

/** A copy being made in the background (sec 105). The log's thread and the
 * copy thread hand it on, never share it: each moves it to the next, the
 * last moves it back to the GUI thread, where it is let go of -- so the
 * blob handles it carries are never released elsewhere.
 */
struct CopyPending
{
    long serial = 0;
    std::shared_ptr<CopyToken> token;
    FileBlobManager* blobManager = nullptr;  ///< the document's: under token
    std::weak_ptr<TransactionLogCore> core;
    std::string where;     ///< the copy's directory
    std::string blobs;     ///< the pool's root/blobs
    std::string readFrom;  ///< the store the workers read
    bool reuse = false;    ///< a version unchanged since may be taken
    int64_t branch = 0;
    int64_t head = 0;
    int64_t num = 0;  ///< the version
    int64_t seq = 0;
    /// num held in the log: a reused one by the log's thread as it finds it,
    /// under the token, else by the GUI thread; read by a let go under it
    bool held = false;
    long marks = 0;     ///< Private::staleMarks the version is the design at
    long unrecordedMarks = 0;  ///< Private::unrecordedMarks then
    double delay = 0;   ///< test hook: seconds the copy thread waits mid-copy
    double posted = 0;  ///< when last handed off the GUI thread
    PhaseClock clock;
    // Made on the log's thread
    std::vector<std::pair<std::string, FileBlobHandle>> files;
    // Made on the copy thread
    std::size_t linked = 0;
    std::size_t written = 0;
    std::size_t kept = 0;
    std::string failure;
    bool done = false;
};

/** `call` on the GUI thread with `p`, from the log's thread or the copy
 * thread, while the copy is not let go of; let go of there otherwise. `p`
 * is moved: nothing of it is left on the calling thread.
 */
template<class Owner>
void toGui(std::shared_ptr<CopyPending>&& p,
           std::function<void(Owner&, const std::shared_ptr<CopyPending>&)> call)
{
    auto token = p->token;
    std::lock_guard<std::mutex> lock(token->mutex);
    if (token->alive) {
        auto owner = static_cast<Owner*>(token->owner);
        QMetaObject::invokeMethod(
            token->context,
            [owner, p = std::move(p), call = std::move(call)]() { call(*owner, p); },
            Qt::QueuedConnection);
    }
    else if (auto app = QCoreApplication::instance()) {
        QMetaObject::invokeMethod(app, [p = std::move(p)]() {}, Qt::QueuedConnection);
    }
}

/// unchangedVersion() on the log's own thread, from the store as that
/// thread has it: no wait for the queue
int64_t reusableVersion(TransactionStore& st, int64_t branch, int64_t head)
{
    LogVersion best;
    for (const auto& v : st.versions()) {
        if (v.branch == branch && v.seq <= head && v.num > best.num) {
            best = v;
        }
    }
    if (best.num <= 0) {
        return 0;
    }
    if (best.seq > 0) {
        // TransactionLogCore::unchangedSince()
        if (head == best.seq) {
            return best.num;
        }
        if (head < best.seq) {
            return 0;
        }
        bool reached = false;
        for (const auto& t : st.chain(head, best.seq)) {
            if (t.seq == best.seq) {
                reached = true;
            }
            else if (t.seq > best.seq && !st.ops(t.seq).empty()) {
                return 0;
            }
        }
        return reached ? best.num : 0;
    }
    for (const auto& t : st.chain(head, 0)) {
        if (!st.ops(t.seq).empty()) {
            return 0;
        }
    }
    return best.num;
}

}  // namespace

// --------------------------------------------------------------------------

struct WorkerPool::Private
{
    struct Proc
    {
        std::unique_ptr<QProcess> process;
        std::unique_ptr<QLocalSocket> socket;
        std::string buffer;
        int number = 0;
        long pid = 0;
        JobId job = 0;          ///< running, 0 for none
        double began = 0;       ///< when it was handed the job
        double spawnedAt = 0;   ///< when it was started, or taken standing
        /// When it last said anything, or was last told what it has to
        /// answer -- started, to open or move, to quit: one not heard from
        /// for too long after that is ended (checkStalled(), sec 75)
        double heardAt = 0;
        std::string log;        ///< where what it says goes
        double idleSince = 0;   ///< when it last had nothing, 0 while busy
        bool ready = false;     ///< the copy is open
        bool quitting = false;  ///< told there is no more
        bool over = false;      ///< finished() ran
        /// finished() is running: what it reads may say the socket went,
        /// whose handler would end it again inside (sec 69)
        bool ending = false;
        bool killed = false;    ///< ended by the pool (kill())
        /// Idle past IdleSeconds and kept, the copy open, for the next job:
        /// the pool's last worker, while memory allows (sec 70)
        bool keptOpen = false;
        /// Its job, or the last it made, changes its copy (Job::writes)
        bool writing = false;
        long made = 0;
        std::size_t resident = 0;
        /// What it was last told to open: the log's version and its row, in
        /// which store, from which copy's directory
        int64_t version = 0;
        int64_t versionSeq = 0;
        std::string store;
        std::string copyDir;     ///< the copy it holds, once it said ready
        std::string nextCopyDir; ///< the copy it was told to open
        /// The copies it was told to open and has not answered for, oldest
        /// first: one told to move on while it still opens the first reads
        /// that one until it says so
        std::deque<std::string> opening;
        long leaseCount = 0;     ///< the last range of string ids it was leased
        /// The expression permissions it decides by, as last sent
        /// (docs/WorkerProcess.md sec 23)
        std::string security;
        JobId lastJob = 0;  ///< the last it made
        bool setUpSince = false;  ///< told to open or move since
        /// Its last open or move: how long it said it took, and when it
        /// said it was ready
        double setupSeconds = 0;
        double setupAt = 0;
        /// Its last job's result as put in here (putIn), for its next move
        json own;
        /// When it was last told to open or move its copy, and how far it
        /// said its open is, of how many steps (sec 104)
        double openingSince = 0;
        long openDone = 0;
        long openOf = 0;
    };
    /// A connection that has not said who it is yet
    struct Stranger
    {
        std::unique_ptr<QLocalSocket> socket;
        std::string buffer;
    };
    struct Entry
    {
        Job job;
        int tries = 0;
        bool running = false;
        bool dropped = false;  ///< cancelled while running: its result is thrown away
        /// The copy it was submitted on: a pinned job is made there only
        std::string copyDir;
        /// What its workers said while making it (sec 27), and how many
        /// more there were than were kept
        std::vector<Message> messages;
        std::size_t messagesLost = 0;
        /// Where in it its worker said it is (Request::at), and where each
        /// worker that died over it was (sec 34)
        std::string at;
        std::vector<std::string> diedAt;
        std::string how;
        /// What the last worker to crash over it said of it (sec 35)
        std::string stack;
        std::string crashLog;
        /// When it was submitted and last handed to a worker, and how long
        /// the worker it went to was opening or moving its copy since it
        /// was submitted (Result::queued, Result::returned, Result::setup)
        double submittedAt = 0;
        double sentAt = 0;
        double setup = 0;
        /// How far its worker said it is, of how many steps (sec 104)
        long done = 0;
        long of = 0;
    };
    /// A copy the design moved past that a pinned job is still made on: its
    /// version stays held until no job is on it (Job::pinned)
    struct Held
    {
        std::weak_ptr<TransactionLogCore> core;
        int64_t version = 0;
    };
    std::map<std::string, Held> heldCopies;
    /// The file a job's handler may write
    std::string outFile(JobId id) const
    {
        return root + "/out/" + std::to_string(id);
    }
    /// Counts the calls in: what went is deleted only on the way into a
    /// call from outside (`entry`), never inside a signal of its own
    struct Depth
    {
        explicit Depth(Private& d, bool entry = false)
            : d(d)
        {
            if (entry && d.depth == 0) {
                d.gone.clear();
                d.strangersGone.clear();
            }
            ++d.depth;
        }
        ~Depth()
        {
            --d.depth;
        }
        Depth(const Depth&) = delete;
        Depth& operator=(const Depth&) = delete;
        Private& d;
    };

    Private(WorkerPool& pool, Document& doc)
        : pool(pool)
        , doc(doc)
    {}

    WorkerPool& pool;
    Document& doc;
    QObject context;  ///< owns the connections to the processes and sockets
    QTimer idleTimer;
    QTimer stallTimer;  ///< while a worker is awaited: checkStalled()
    /// The copy gone stale and the document quiet for MoveWhenIdleSeconds:
    /// the newer copy made then, and the workers moved to it, before a job
    /// waits for both (docs/WorkerProcess.md sec 57)
    QTimer moveTimer;
    long idleCopies = 0;
    /// The last takeCopy() calls, part by part (Info::copyPhases)
    std::vector<std::vector<std::pair<std::string, double>>> copyPhases;
    bool quietMove = false;  ///< takeCopy() called by moveWhenIdle()
    std::size_t blobsLinked = 0;
    std::size_t blobsWritten = 0;
    std::size_t blobsKept = 0;
    /// A copy made in the background (Workers/CopyInBackground,
    /// docs/WorkerProcess.md sec 105): the one being made, null for none
    std::shared_ptr<CopyPending> pending;
    long pendingSerial = 0;
    long backgroundCopies = 0;
    long abandonedCopies = 0;
    /// Counted each time the design moves past the copy (`stale` set) and
    /// each time a write no row records is made (`unrecorded` set): what a
    /// copy made in the background compares, at its install, with the
    /// counts when its version was taken
    long staleMarks = 0;
    long unrecordedMarks = 0;
    /// The copies let go of whose thread may still be writing a blob into
    /// the pool's directory: waited for before it goes (~WorkerPool)
    std::vector<std::weak_ptr<CopyToken>> copiesLetGo;
    enum class Background
    {
        NotHere,  ///< not made in the background: made here, as ever
        Started,
        Failed,   ///< `reason` says why
    };
    Background copyInBackground();
    void versionForPending(const std::shared_ptr<CopyPending>& p);
    void installPending(const std::shared_ptr<CopyPending>& p);
    /// The copy being made in the background let go of: the threads touch
    /// nothing of the pool's from here, its version is not held
    void abandonPending(const char* why);
    bool copyDirectory(std::string& where);
    void installCopy(const std::string& where, const std::string& file,
                     const std::string& readFrom, int64_t num, int64_t seq, bool held,
                     bool staleAfter, bool unrecordedAfter, PhaseClock& clock);
    void armMove();
    void moveWhenIdle();
    /// Workers switched off (Preferences/Workers: Enabled): every worker
    /// not in a job goes now, a kept one and its copy with it; one in a
    /// job finishes, puts in, and goes (idleSeconds() is 0)
    void switchedOff();
    fastsignals::scoped_connection switchWatch;
    std::unique_ptr<QLocalServer> server;
    std::string token;
    std::string dir;   ///< the copy's: root/copy-<k>
    /// The pool's directory, for as long as it lives: the settings, the
    /// logs, the results, the blobs put out, and the copies
    std::string root;
    std::string blobs;  ///< root/blobs: what the store keeps in files, by content
    std::string copy;  ///< the document's copy, empty when none stands
    std::string store;  ///< the store the workers read the version from, if they do
    std::weak_ptr<TransactionLogCore> leased;  ///< the log holding `version` for them
    int64_t version = 0;  ///< the log's version the copy is, 0 for a saved copy
    int64_t versionSeq = 0;  ///< the row the version's state is at
    /// The design changed since the copy was taken (sec 4)
    bool stale = false;
    /// And by a write no transaction recorded -- undo off, a script with
    /// no transaction: the log's rows do not add up to the next copy, and
    /// the workers open it whole
    bool unrecorded = false;
    long moves = 0;
    long reopens = 0;
    long ended = 0;
    long kept = 0;
    /// Seconds and count of the workers' starts, to their copy open
    std::pair<double, long> starts {0.0, 0};
    long leases = 0;
    long leasesAsked = 0;
    /// Copies before this one, gone once no worker is on one
    std::vector<std::string> oldCopies;
    std::vector<std::string> proxies;
    /// Objects whose Python class this process could not make (an import
    /// failed): made by their base class here, and so by a worker -- not
    /// unfit there (docs/WorkerProcess.md sec 93, report 294)
    std::vector<std::string> unmadeHere;
    std::string program;
    std::deque<JobId> queue;
    std::map<JobId, Entry> jobs;
    std::vector<std::unique_ptr<Proc>> procs;
    std::vector<std::unique_ptr<Proc>> gone;
    std::vector<std::unique_ptr<Stranger>> strangers;
    std::vector<std::unique_ptr<Stranger>> strangersGone;
    std::map<std::string, std::pair<double, long>> costs;  ///< seconds and count, by kind
    std::size_t resident = 0;
    JobId next = 1;
    int limit = 1;
    int spawned = 0;
    int adopted = 0;  ///< of them, taken standing (sec 69)
    long keptOpen = 0;  ///< times its last worker was kept past IdleSeconds (sec 70)
    /// The job a client waits for in claim(): not queued again if its
    /// worker dies meanwhile
    JobId claiming = 0;
    long stalled = 0;  ///< workers ended for not answering (checkStalled())
    long spoiledCount = 0;  ///< workers let go of for a copy ahead (retire())
    long letGo = 0;     ///< of them, let go of for the memory
    /// While a worker is kept open anywhere: memory looked at every
    /// KeepOpenCheckSeconds, and the one kept longest let go of while it
    /// does not allow keeping (sec 70)
    static void watchMemory();
    static void checkMemory();
    /// checkMemory() if its timer is running and its interval has passed:
    /// a poll without an event loop, where the timer never fires
    static void checkMemoryDue();
    int failedInRow = 0;
    long done = 0;
    long failed = 0;
    std::string reason;
    /// The last start() failed for want of workers to be had at all -- no
    /// socket, no process -- not for the document (Info::available)
    bool unavailable = false;
    bool copying = false;
    int depth = 0;
    double lastClaim = -1e9;
    bool starved = false;
    fastsignals::scoped_connection changed;
    /// An object made or deleted, a property added or removed: no value
    /// changes, and the copy is stale all the same
    std::vector<fastsignals::scoped_connection> made;

    double meanCost(const std::string& kind) const
    {
        auto it = costs.find(kind);
        return it == costs.end() || !it->second.second
            ? 0.0
            : it->second.first / static_cast<double>(it->second.second);
    }

    bool listen();
    bool takeCopy();
    json setupFor(Proc& proc);
    bool lease(Proc& proc, json& range, bool stale = false);
    void pruneCopies();
    void dropReached(const DocumentObject* obj, const std::string& why,
                     const Property* prop = nullptr);
    bool exportBlobs(TransactionLogCore& core, int64_t num);
    void dropCopy();
    bool spawn();
    /// The standing worker taken as one of these (sec 69): false for none
    bool adopt();
    /// `proc`'s socket read here, and the setup sent
    void attach(Proc& proc, json setup);
    void accept();
    void readStranger(Stranger& s);
    void read(Proc& proc);
    void handle(Proc& proc, const json& header);
    /// No worker can work on the copy, and why: said, and its jobs handed
    /// back Unfit, for this process to do
    void cannotWork(const std::string& why);
    /// Of the files a worker says its copy lacks, `{hash: [Object.Property]}`,
    /// the first property whose file this document has and can read; empty for none
    std::string lackedOfOurs(const json& lacks) const;
    void finished(Proc& proc);
    /// How `proc`'s process ended, once it has
    static std::string endedHow(const Proc& proc);
    /// What a worker that went said of its crash in its log (sec 35), put in
    /// the crash log: the report's text, empty for none
    std::string crashOf(const Proc& proc, JobId job, std::string& how, std::string& crashLog);
    void dispatch(Proc& proc);
    /// Hand job `id` to `proc`, which has none
    void sendJob(Proc& proc, JobId id);
    /// The pinned jobs of the copy at `was` (Job::pinned), the design moved
    /// past it: each queued one handed to a worker still on it, or back
    /// Cancelled; true if one is made there now
    bool keepPinned(const std::string& was, std::vector<std::pair<std::function<void(Result&)>, Result>>& told);
    void grow();
    /// grow()'s rule for whether another worker may start, the demand
    /// aside: under the limit, each worker having made a job -- so what
    /// one holds is known -- and the memory left fitting one more
    bool roomForAnother() const;
    /// grow()'s demand side for a client taking results as they come:
    /// another worker only once it had to wait for one
    bool consuming() const
    {
        return now() - lastClaim < 2.0;
    }
    void deliver(JobId id, Result& result);
    /// What the job's workers said, into its result
    static void takeMessages(Entry& entry, Result& result)
    {
        result.messages = std::move(entry.messages);
        entry.messages.clear();
        if (entry.messagesLost) {
            Message more;
            more.level = Base::LogStyle::Warning;
            more.recipient = Base::IntendedRecipient::Developer;
            more.content = Base::ContentType::Untranslatable;
            more.worker = result.messages.empty() ? 0 : result.messages.back().worker;
            more.text = std::to_string(entry.messagesLost)
                + " more of what it said while making a job (" + entry.job.kind
                + ") are in its log\n";
            result.messages.push_back(std::move(more));
            entry.messagesLost = 0;
        }
    }
    void checkIdle();
    /// Let go of `proc`, whose copy is ahead of the document: told to quit,
    /// and the queue goes on with another
    void retire(Proc& proc);
    /// `proc` was started or told to open, move or quit: awaited from now
    void awaited(Proc& proc);
    /// End a worker that has not answered in time: one started or told to
    /// open or move that is not ready after Workers/ReadySeconds (300), one
    /// told to quit that has not gone after Workers/QuitSeconds (30); 0 for
    /// no end. Not one in a job, whose time is the job's
    void checkStalled();
    void kill(Proc& proc);
    /** A running job was dropped (docs/WorkerProcess.md sec 26): its
     * worker is ended if the job has run past endAfter(), so what it goes
     * on making does not hold it. One that has run less is let finish: it
     * is as likely near its end as not, and a new worker -- started,
     * opening the copy whole, importing what its jobs need -- costs more
     * than it saves. Edits drop short jobs all the time
     */
    void endDropped(const std::vector<JobId>& ids);
    double startSeconds() const
    {
        return starts.second ? starts.first / static_cast<double>(starts.second) : 0.0;
    }
    double endAfter() const
    {
        return std::max(startSeconds(), App::WorkerParams::getEndDroppedAfter());
    }
    Proc* making(JobId id) const;
    void changedNotice()
    {
        WorkerPool::signalChanged(pool);
    }
};

bool WorkerPool::Private::listen()
{
    if (server && server->isListening()) {
        return true;
    }
    // A socket wants a Qt application, made only on the main thread: with
    // none, on another thread, the work is made here and the pool says so
    // -- not unavailable, a start from the main thread still has workers
    // (docs/WorkerProcess.md sec 113)
    if (!Application::ensureCoreApplication()) {
        reason = std::string("cannot listen for workers: ")
            + Application::noCoreApplicationReason();
        return false;
    }
    server = std::make_unique<QLocalServer>();
    // Only this user's processes may connect, and only those told the token
    server->setSocketOptions(QLocalServer::UserAccessOption);
    token = randomToken();
    static int serial = 0;
    // In the sockets' own folder, by its path, never the temporary folder:
    // a long TMPDIR there left a session with no workers and nothing said
    // (docs/WorkerProcess.md sec 89)
    std::string path;
    std::string why;
    if (!LocalSockets::serverName(LocalSockets::Kind::Pool,
                                  static_cast<long>(QCoreApplication::applicationPid()),
                                  ++serial,
                                  token,
                                  path,
                                  why)) {
        reason = "cannot listen for workers: " + why;
        unavailable = true;
        LocalSockets::sayCannotListen(LocalSockets::Kind::Pool, why);
        server.reset();
        return false;
    }
    const QString name = QString::fromStdString(path);
    QLocalServer::removeServer(name);
    if (!server->listen(name)) {
        why = LocalSockets::cannotListen(path, server->errorString().toStdString());
        reason = "cannot listen for workers: " + why;
        unavailable = true;
        LocalSockets::sayCannotListen(LocalSockets::Kind::Pool, why);
        server.reset();
        return false;
    }
    QObject::connect(server.get(), &QLocalServer::newConnection, &context, [this]() {
        Depth guard(*this);
        accept();
    });
    return true;
}

namespace
{
/// The newest version of the document's branch that nothing since changed
/// the document from -- after an open, the open's own -- or 0
/// (docs/WorkerProcess.md sec 21): a copy of it is the document as it is,
/// and the snapshot that would make one again (every shape's sharing
/// analysed again, 0.35-0.5 s in the console, 1.3-1.5 s in the GUI) is not
/// taken. The rows after it are records: the version's own, a save's, a
/// recompute's.
int64_t unchangedVersion(Document& doc)
{
    TransactionLog* log = doc.getTransactionLog();
    if (!log || doc.hasPendingTransaction() || doc.isPerformingTransaction()
        || doc.testStatus(Document::PartialDoc) || doc.testStatus(Document::Restoring)) {
        return 0;
    }
    auto& core = TransactionLogCore::of(doc.getFileHistory());
    core.flush();
    auto& store = core.store();
    const int64_t head = log->head();
    LogVersion best;
    for (const auto& v : store.versions()) {
        if (v.branch == log->branch() && v.seq <= head && v.num > best.num) {
            best = v;
        }
    }
    if (best.num <= 0) {
        return 0;
    }
    if (best.seq > 0) {
        return core.unchangedSince(head, best.seq) ? best.num : 0;
    }
    // At the root, before any row: every row of the branch a record
    for (const auto& t : store.chain(head, 0)) {
        if (!store.ops(t.seq).empty()) {
            return 0;
        }
    }
    return best.num;
}
}  // namespace

bool WorkerPool::Private::copyDirectory(std::string& where)
{
    program = workerProgram();
    if (program.empty()) {
        reason = "no console program found to run the workers";
        unavailable = true;
        return false;
    }
    if (doc.getDependentDocuments(false).size() > 1) {
        reason = "the document links to others, which a worker would not find";
        return false;
    }
    if (root.empty()) {
        // The pool's, for as long as it lives: what every copy shares -- the
        // blobs put out for the workers, by content, their logs, their
        // results
        static int serial = 0;
        root = WorkerPool::privateDirectory("Workers", std::to_string(++serial));
        if (root.empty()) {
            reason = "cannot make a directory for the workers in " + Application::getTempPath();
            return false;
        }
    }
    if (!Base::FileInfo(root + "/out").createDirectories()) {
        reason = "cannot make " + root;
        return false;
    }
    static int copies = 0;
    where = root + "/copy-" + std::to_string(++copies);
    {
        Base::FileInfo info(where);
        if (info.exists()) {
            removeTree(where);
        }
        if (!info.createDirectories()) {
            reason = "cannot make " + where;
            return false;
        }
    }
    return true;
}

bool WorkerPool::Private::takeCopy()
{
    if (!copy.empty() && !stale) {
        return true;
    }
    // One being made in the background is not waited for: a job needs the
    // copy now, and it is made here, as ever (sec 105)
    abandonPending("a copy is needed at once");
    // Where the time goes, part by part (Info::copyPhases): what is still
    // on this thread is what the window waits for
    PhaseClock clock;
    clock.phases.emplace_back("why", quietMove ? 1.0 : 0.0);
    auto mark = [&clock](const char* name) {
        clock.mark(name);
    };
    blobsLinked = 0;
    blobsWritten = 0;
    blobsKept = 0;
    std::string where;
    if (!copyDirectory(where)) {
        return false;
    }
    std::string file;
    std::string failure;
    std::string readFrom;
    int64_t num = 0;
    int64_t seq = 0;
    bool held = false;
    {
        Base::FlagToggler<bool> flag(copying);
        // A version of the log (docs/WorkerProcess.md sec 3): the design as
        // a save serialises it, with no save -- nothing put back, nothing
        // recomputed, no archive -- written out as an unpacked project with
        // the file's strings, which a version does not carry
        mark("prepare");
        if (App::WorkerParams::getFromLog()) {
            try {
                // What a script or an event that is no command wrote is
                // committed first, as a save commits it: its row is what a
                // worker moves along. An explicit transaction stays open,
                // and the copy is then saved
                doc.commitImplicitTransaction();
                mark("commit");
                if (doc.getTransactionLog()) {
                    // What the log's own thread has still to write, waited
                    // for here rather than inside unchangedVersion()
                    TransactionLogCore::of(doc.getFileHistory()).flush();
                }
                mark("flush before");
                // Not one a write in no row came after: the log's rows say
                // nothing of it, and the version would be without it
                // Nor one while an object would run only by a link: a
                // version written otherwise holds it clean (register 437)
                num = App::WorkerParams::getReuseVersion() && !unrecorded
                        && !WorkerPool::anyRunsByALink(doc)
                    ? unchangedVersion(doc)
                    : 0;
                mark("unchanged");
                if (num > 0) {
                    FC_LOG(doc.getName() << ": the workers copy version " << num
                                         << ", unchanged since");
                }
                else {
                    num = doc._snapshotToLog("workers", "workers");
                    mark("snapshot");
                }
                if (num > 0) {
                    auto& core = TransactionLogCore::of(doc.getFileHistory());
                    core.flush();
                    mark("flush after");
                    for (const auto& v : core.store().versions()) {
                        if (v.num == num) {
                            seq = v.seq;
                        }
                    }
                    mark("versions");
                    const bool exported =
                        App::WorkerParams::getReadStore() && exportBlobs(core, num);
                    mark("export blobs");
                    if (exported) {
                        // The workers read the version from this process's
                        // store themselves (sec 3): only the blobs it keeps
                        // in files of its own are put out, once each.
                        // Held while the copy stands: a worker started
                        // later reads it too
                        readFrom = doc.getFileHistory().directory() + "/history/log.db";
                        core.holdVersion(num, true);
                        held = true;
                    }
                }
                if (num > 0 && readFrom.empty()) {
                    auto& core = TransactionLogCore::of(doc.getFileHistory());
                    const std::string folder = where + "/version";
                    Document::materialiseVersion(core, num, folder, false);
                    StringHasherRef hasher = doc.getStringHasher();
                    Base::ofstream out(Base::FileInfo(folder + "/" + Document::stringTableName()),
                                       std::ios::out | std::ios::binary);
                    const std::string table = hasher ? hasher->saveTable() : std::string();
                    out.write(table.data(), static_cast<std::streamsize>(table.size()));
                    if (!out) {
                        THROWM(Base::FileException, "cannot write the string table");
                    }
                    file = folder;
                    mark("materialise");
                }
            }
            catch (Base::Exception& e) {
                FC_LOG(doc.getName() << ": no version of the log for the workers: " << e.what());
                if (held) {
                    TransactionLogCore::of(doc.getFileHistory()).holdVersion(num, false);
                }
                held = false;
                num = 0;
                seq = 0;
                readFrom.clear();
                file.clear();
            }
        }
        if (file.empty() && readFrom.empty()) {
            // A transaction is open, or the log is off: a copy saved as a
            // save writes it, which puts an Animation's rest values back
            // and its pose again
            num = 0;
            seq = 0;
            // Named as the document, which an open names itself by, and in
            // this program's format: a worker needs all the document has
            file = where + "/" + doc.getName() + "."
                + Document::getFileExtension(Document::getCurrentSchemaVersion());
            try {
                // Its links name their files as the document's do
                CopyWaysKept ways(&doc);
                if (!doc.saveCopy(file.c_str(), false)) {
                    file.clear();
                }
            }
            catch (Base::Exception& e) {
                failure = e.what();
                file.clear();
            }
            mark("save copy");
        }
    }
    if (file.empty() && readFrom.empty()) {
        removeTree(where);
        reason = "the document could not be copied for the workers"
            + (failure.empty() ? std::string() : ": " + failure);
        return false;
    }
    installCopy(where, file, readFrom, num, seq, held, false, false, clock);
    return true;
}

void WorkerPool::Private::installCopy(const std::string& where, const std::string& file,
                                      const std::string& readFrom, int64_t num, int64_t seq,
                                      bool held, bool staleAfter, bool unrecordedAfter,
                                      PhaseClock& clock)
{
    auto mark = [&clock](const char* name) {
        clock.mark(name);
    };
    // A copy standing that the design moved past: the workers on it are
    // moved to the new one (docs/WorkerProcess.md sec 4)
    const bool again = !copy.empty();
    // The copy before is let go of: its version is not held any more -- a
    // worker moving from it reads the rows after it, and the values of the
    // new one -- and its directory goes once no worker is on it. Unless a
    // pinned job is made on it: handed to a worker before that worker is
    // told to move (a socket keeps order), the version held until it is done
    const std::string was = dir;
    const Held before {leased, version};
    leased.reset();
    if (!dir.empty()) {
        oldCopies.push_back(dir);
    }
    dir = where;
    version = num;
    versionSeq = seq;
    store = readFrom;
    if (held) {
        leased = doc.getFileHistory().logCore();
    }
    std::vector<std::pair<std::function<void(Result&)>, Result>> told;
    if (!was.empty() && keepPinned(was, told) && !before.core.expired()) {
        heldCopies[was] = before;
    }
    else if (auto core = before.core.lock()) {
        core->holdVersion(before.version, false);
    }
    mark("swap");
    // Its own copy of the settings: a console program writes them back as
    // it exits, which would race this one's
    GetApplication().GetUserParameter().SaveDocument((root + "/user.cfg").c_str());
    GetApplication().GetSystemParameter().SaveDocument((root + "/system.cfg").c_str());
    mark("settings");
    // The objects with a Python class here: one a worker has not got would
    // recompute to nothing there
    proxies.clear();
    unmadeHere.clear();
    {
        Base::PyGILStateLocker lock;
        std::vector<Property*> props;
        for (auto obj : doc.getObjects()) {
            // a tool's preview is not in the copy (register 1232)
            if (obj->isPreview()) {
                continue;
            }
            auto proxy = freecad_cast<PropertyPythonObject*>(obj->getPropertyByName("Proxy"));
            if (proxy && !proxy->getValue().isNone()) {
                proxies.emplace_back(obj->getNameInDocument());
            }
            // Its class not made here (WorkerRecompute's unmadeHere()): the
            // worker's copy fails the same import, and is fit all the same
            props.clear();
            obj->getPropertyList(props);
            for (auto prop : props) {
                auto py = freecad_cast<PropertyPythonObject*>(prop);
                if (py && !py->restoreError().empty()) {
                    unmadeHere.emplace_back(obj->getNameInDocument());
                    break;
                }
            }
        }
    }
    mark("proxies");
    copy = store.empty() ? file : store;
    // What changed while a copy was made in the background is not in it
    stale = staleAfter;
    if (!changed.connected()) {
        // A change of the design makes the copy stale, and drops the jobs
        // it reaches. An Animation's own properties are its business: it
        // says when its frames change
        changed = doc.signalChangedObject.connect([this](const DocumentObject& obj,
                                                         const Property& prop) {
            if (copying || copy.empty() || doc.testStatus(Document::Recomputing)
                || (WriteScope::causes() & WriteCause::Animation)
                || obj.isDerivedFrom<Animation>()) {
                return;
            }
            const unsigned fx = doc.writeEffects(prop);
            if (!(fx & WriteEffect::Dirty)) {
                return;
            }
            // What one object's own recompute derives, made outside a
            // recompute of the document -- Document::recomputeFeature(), a
            // drawing's projection ending on its thread (TechDraw's
            // startMaking): no change of the design. The copy is behind by
            // it; the jobs stand, and a recompute's result for that object
            // is the later one, made from what the whole recompute made
            // (docs/WorkerProcess.md sec 92)
            // An older file's looks adopted as its read ends: how the
            // objects are drawn, read by no execute(); the copy is behind by
            // it as by a derived output, and the jobs stand (register 302)
            if (obj.isRecomputing()
                || (WriteScope::causes() & (WriteCause::Recompute | WriteCause::Adoption))) {
                stale = true;
                ++staleMarks;
                armMove();
                changedNotice();
                return;
            }
            // An edit -- a command's, a script's, an undo -- or what the
            // program fitted or kept by itself: a client that was asked for
            // its job makes it again after the second, and leaves it to the
            // edit's own recompute after the first
            const bool edit = doc.isPerformingTransaction()
                || ((fx & WriteEffect::Step)
                    && !(WriteScope::causes() & (WriteCause::ViewFit | WriteCause::Bookkeeping)));
            FC_LOG(doc.getName() << ": " << (obj.getNameInDocument() ? obj.getNameInDocument() : "?")
                   << "." << (prop.getName() ? prop.getName() : "?") << " written, "
                   << (edit ? "an edit" : "no edit") << " (effects " << fx << ", causes "
                   << WriteScope::causes() << ")");
            dropReached(&obj,
                        edit ? WorkerPool::designChangedBy(&obj, &prop, "written")
                             : std::string(WorkerPool::NotAnEdit),
                        &prop);
        });
        auto object = [this](const char* what) {
            return [this, what](const DocumentObject& obj) {
                if (copying || copy.empty() || obj.isDerivedFrom<Animation>()) {
                    return;
                }
                FC_LOG(doc.getName() << ": " << (obj.getNameInDocument() ? obj.getNameInDocument() : "?")
                       << " " << what << " (causes " << WriteScope::causes() << ")");
                dropReached(&obj, WorkerPool::designChangedBy(&obj, nullptr, what));
            };
        };
        made.emplace_back(doc.signalNewObject.connect(object("added")));
        made.emplace_back(doc.signalDeletedObject.connect(object("deleted")));
        auto property = [this](const char* what) {
            return [this, what](const Property& prop) {
                auto obj = freecad_cast<DocumentObject*>(prop.getContainer());
                if (copying || copy.empty() || !obj || obj->getDocument() != &doc
                    || obj->isDerivedFrom<Animation>()) {
                    return;
                }
                // One that no save writes is no part of the design, and the
                // copy has none of it: a shape's cache, given to an object the
                // first time a shape is asked of it, dropped the recompute a
                // worker was making (register 1266)
                if (WorkerRecompute::notSaved(prop)) {
                    return;
                }
                // Added or removed by a recompute: as a value it wrote, above
                if (obj->isRecomputing()
                    || (WriteScope::causes() & (WriteCause::Recompute | WriteCause::Adoption))) {
                    stale = true;
                    ++staleMarks;
                    armMove();
                    changedNotice();
                    return;
                }
                FC_LOG(doc.getName() << ": " << (obj->getNameInDocument() ? obj->getNameInDocument() : "?")
                       << "." << (prop.getName() ? prop.getName() : "?") << " " << what
                       << " (causes " << WriteScope::causes() << ")");
                dropReached(obj, WorkerPool::designChangedBy(obj, &prop, what));
            };
        };
        made.emplace_back(
            GetApplication().signalAppendDynamicProperty.connect(property("added")));
        made.emplace_back(
            GetApplication().signalRemoveDynamicProperty.connect(property("removed")));
    }
    if (again) {
        // Told in turn, after whatever job each is on: a socket keeps order,
        // so a job sent after this is made on the new copy
        std::vector<Proc*> list;
        for (auto& proc : procs) {
            list.push_back(proc.get());
        }
        for (auto proc : list) {
            if (proc->over || proc->quitting || !proc->socket) {
                continue;
            }
            json setup = setupFor(*proc);
            proc->ready = false;
            if (!send(*proc->socket, setup)) {
                kill(*proc);
            }
        }
    }
    mark("tell workers");
    unrecorded = unrecordedAfter;
    pruneCopies();
    mark("prune");
    for (auto& [done, result] : told) {
        try {
            done(result);
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
        catch (std::exception& e) {
            FC_ERR("a worker job's client: " << e.what());
        }
    }
    mark("clients");
    auto& phases = clock.phases;
    // What this thread spent: every part but those made off it ("bg ...")
    double here = 0;
    for (const auto& [name, value] : phases) {
        if (name != "why" && name.compare(0, 3, "bg ") != 0) {
            here += value;
        }
    }
    phases.emplace_back("blobs linked", static_cast<double>(blobsLinked));
    phases.emplace_back("blobs written", static_cast<double>(blobsWritten));
    phases.emplace_back("blobs kept", static_cast<double>(blobsKept));
    phases.emplace_back("here", here);
    phases.emplace_back("total", now() - clock.began);
    if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
        std::ostringstream s;
        for (const auto& [name, value] : phases) {
            s << " " << name << " " << value;
        }
        FC_LOG(doc.getName() << ": the workers' copy:" << s.str());
    }
    copyPhases.push_back(std::move(phases));
    if (copyPhases.size() > 8) {
        copyPhases.erase(copyPhases.begin());
    }
    if (stale) {
        armMove();
    }
}

namespace
{
/// The modules of tests this process has loaded, which a worker may import too
std::vector<std::string> loadedTests()
{
    Base::PyGILStateLocker lock;
    std::vector<std::string> names;
    try {
        Py::Module saved(PyImport_ImportModule("freecad.savednames"), true);
        if (saved.isNull()) {
            throw Py::Exception();
        }
        Py::Sequence found(Py::Callable(saved.getAttr("loaded_tests")).apply(Py::Tuple()));
        for (const auto& name : found) {
            names.push_back(Py::String(name).as_std_string());
        }
    }
    catch (Py::Exception&) {
        PyErr_Clear();
    }
    return names;
}

/// In a worker: what the asking process refuses and has loaded, taken with a
/// copy, before it is opened
void takeRefusals(const json& header)
{
    PropertyPythonObject::setRefusedThere(
        header.value("refusedClasses", std::set<std::string>()));
    Base::PyGILStateLocker lock;
    try {
        Py::Module saved(PyImport_ImportModule("freecad.savednames"), true);
        if (saved.isNull()) {
            throw Py::Exception();
        }
        Py::List names;
        for (const auto& name : header.value("testModules", std::vector<std::string>())) {
            names.append(Py::String(name));
        }
        saved.setAttr("tests_there", names);
    }
    catch (Py::Exception&) {
        // Not taken: no module of tests is imported
        PyErr_Clear();
    }
}
}  // namespace

json WorkerPool::Private::setupFor(Proc& proc)
{
    // The document's name and label: an export names what it writes by them
    // (docs/WorkerProcess.md sec 24)
    json setup {{"type", "setup"},
                {"proxies", proxies},
                {"unmadeHere", unmadeHere},
                {"refusedClasses", PropertyPythonObject::refusedClasses()},
                {"testModules", loadedTests()},
                {"name", doc.getName()},
                {"label", doc.Label.getStrValue()},
                {"relayLog", App::WorkerParams::getRelayLog()}};
    if (!store.empty()) {
        // A version read from this process's store, into a folder of its own
        setup["store"] = store;
        setup["version"] = version;
        setup["blobs"] = blobs;
        setup["document"] = dir + "/worker" + std::to_string(proc.number);
        if (proc.version > 0 && proc.versionSeq > 0 && versionSeq > 0 && proc.store == store
            && !unrecorded) {
            // Where it is: it moves from there along the log's rows
            setup["from"] = proc.version;
            setup["fromSeq"] = proc.versionSeq;
            setup["toSeq"] = versionSeq;
            if (!proc.own.is_null()) {
                setup["own"] = proc.own;
            }
        }
    }
    else {
        setup["document"] = copy;
    }
    // The ids it gives new strings (sec 15): a range this process's table
    // will never give, leased once; the worker asks for more as it runs out
    json range;
    if (!proc.leaseCount && lease(proc, range)) {
        setup["ids"] = range;
    }
    // How this table spells a name's index (StringHasher::setIndexedNames):
    // a copy opened from the log takes the new-document mode, and would
    // spell every name it makes otherwise than this table -- each reference
    // here to what it made then missed, and was searched for by geometry
    // (docs/WorkerProcess.md sec 20)
    if (StringHasherRef hasher = doc.getStringHasher()) {
        setup["indexed"] = hasher->getIndexedNames();
        // Spelled as this table spells, by digests where it does
        // (docs/StringTableContentIds.md sec 3.2)
        if (hasher->getContentIds()) {
            setup["contentids"] = true;
            setup["registry"] = StringHasher::registryToText(hasher->spellingRegistry());
        }
    }
    // Decided as here: what this process grants is what the worker grants,
    // not whatever its own read of grants.json says (docs/WorkerProcess.md
    // sec 23)
    proc.security = ExpressionSecurity::Runtime::instance().exportState();
    setup["security"] = proc.security;
    proc.version = store.empty() ? 0 : version;
    proc.versionSeq = store.empty() ? 0 : versionSeq;
    proc.store = store;
    proc.nextCopyDir = dir;
    proc.opening.push_back(dir);
    proc.own = json();
    proc.setUpSince = true;
    proc.openingSince = now();
    proc.openDone = 0;
    proc.openOf = 0;
    awaited(proc);
    return setup;
}

bool WorkerPool::Private::lease(Proc& proc, json& range, bool stale)
{
    // Out of this process's own counter (docs/WorkerProcess.md sec 15): a
    // string the worker gives one of these comes back under it, and none
    // this table gives itself, now or after a save, is one of them. Small
    // to start, doubling as a worker asks again: what goes unused is never
    // given, and an id is 32 bits on Windows
    StringHasherRef hasher = doc.getStringHasher();
    if (!hasher) {
        return false;
    }
    const long first = std::max<long>(16, App::WorkerParams::getIdBlock());
    // A range let go for being below ids the worker has read since, not
    // for want of ids (sec 32): a small one in its place, which doubles
    // again should the job run out of it
    const long count = stale ? std::min<long>(first, 1L << 10)
        : proc.leaseCount ? std::max(proc.leaseCount, std::min(proc.leaseCount * 2, 1L << 20))
                          : first;
    const long at = hasher->reserveBlock(count);
    if (!at) {
        return false;
    }
    proc.leaseCount = count;
    ++leases;
    range = json {{"first", at}, {"count", count}};
    return true;
}

void WorkerPool::Private::pruneCopies()
{
    for (auto it = oldCopies.begin(); it != oldCopies.end();) {
        bool used = false;
        for (auto& proc : procs) {
            if (!proc->over
                && (proc->copyDir == *it || proc->nextCopyDir == *it
                    || std::find(proc->opening.begin(), proc->opening.end(), *it)
                        != proc->opening.end())) {
                used = true;
            }
        }
        // A pinned job made on it (Job::pinned): the worker making it is
        // told to move once it is done, the copy goes after that
        for (const auto& kv : jobs) {
            if (kv.second.job.pinned && kv.second.running && kv.second.copyDir == *it) {
                used = true;
            }
        }
        if (used) {
            ++it;
            continue;
        }
        auto held = heldCopies.find(*it);
        if (held != heldCopies.end()) {
            if (auto core = held->second.core.lock()) {
                core->holdVersion(held->second.version, false);
            }
            heldCopies.erase(held);
        }
        if (!App::WorkerParams::getKeepJob()) {
            removeTree(*it);
        }
        it = oldCopies.erase(it);
    }
}

void WorkerPool::Private::armMove()
{
    const double delay = App::WorkerParams::getMoveWhenIdleSeconds();
    if (delay <= 0 || !stale || copy.empty()) {
        return;
    }
    // Only workers there are: none is started for it
    bool live = false;
    for (auto& proc : procs) {
        live = live || (!proc->over && !proc->quitting && proc->socket);
    }
    if (live) {
        moveTimer.start(timerMs(delay));
    }
}

void WorkerPool::Private::switchedOff()
{
    moveTimer.stop();
    // A copy being made in the background is let go of whatever runs: put
    // in place, it would tell the workers to move, switched off. Its folder
    // is no worker's: it goes now (docs/WorkerProcess.md sec 105)
    if (pending) {
        abandonPending("workers switched off");
        pruneCopies();
    }
    bool busy = !queue.empty();
    for (auto& proc : procs) {
        if (proc->over || proc->quitting) {
            continue;
        }
        if (proc->job) {
            busy = true;
            continue;
        }
        FC_LOG(doc.getName() << ": worker " << proc->number << " let go of: workers switched off");
        proc->keptOpen = false;
        proc->quitting = true;
        awaited(*proc);
        if (!proc->socket || !send(*proc->socket, json {{"type", "quit"}})) {
            kill(*proc);
        }
    }
    for (auto& [id, entry] : jobs) {
        busy = busy || entry.running;
    }
    if (!busy) {
        dropCopy();
    }
    changedNotice();
}

void WorkerPool::Private::moveWhenIdle()
{
    if (!stale || copy.empty() || !supported()) {
        return;
    }
    // Not in the middle of something: what it is doing makes the copy stale
    // again, or a job takes the copy itself. What a script or an event wrote
    // is committed, as takeCopy() and the GUI's closer commit it; a
    // transaction still open is a command's, and would have the copy saved
    // whole, not written as a version
    const bool busy = doc.testStatus(Document::Recomputing)
        || doc.testStatus(Document::Restoring) || doc.isPerformingTransaction();
    if (!busy) {
        doc.commitImplicitTransaction();
    }
    if (busy || doc.hasPendingTransaction()) {
        armMove();
        return;
    }
    if (!queue.empty()) {
        return;
    }
    for (auto& [id, entry] : jobs) {
        if (entry.running && !App::WorkerParams::getMoveBesideJobs()) {
            return;
        }
    }
    // Still a worker to move: one that went meanwhile (IdleSeconds) leaves
    // nothing to make the copy for
    bool live = false;
    for (auto& proc : procs) {
        live = live || (!proc->over && !proc->quitting && proc->socket);
    }
    if (!live) {
        return;
    }
    if (pending) {
        return;  // one is being made: its install looks again
    }
    switch (copyInBackground()) {
        case Background::Started:
            return;
        case Background::Failed:
            FC_LOG(doc.getName() << ": no newer copy for the workers while quiet: " << reason);
            return;
        case Background::NotHere:
            break;
    }
    quietMove = true;
    const bool took = takeCopy();
    quietMove = false;
    if (!took) {
        // The next job tries again, and says why it cannot be had
        FC_LOG(doc.getName() << ": no newer copy for the workers while quiet: " << reason);
        return;
    }
    ++idleCopies;
    FC_LOG(doc.getName() << ": the workers moved to version " << version << " while quiet");
    changedNotice();
}

namespace
{
/// The blob files version `p.num` reaches, as exportBlobs() walks them, on
/// the log's own thread: the store as that thread has it, the blobs the log
/// holds, and the document's own (its blob manager, under the token)
void walkPending(CopyPending& p, TransactionStore& st,
                 const std::function<FileBlobHandle(const std::string&)>& held)
{
    for (const auto& v : st.versions()) {
        if (v.num == p.num) {
            p.seq = v.seq;
        }
    }
    std::set<std::string> seen;
    std::vector<std::string> todo;
    for (const auto& e : st.manifest(p.num)) {
        todo.push_back(e.hash);
    }
    while (!todo.empty()) {
        std::string hash = std::move(todo.back());
        todo.pop_back();
        if (hash.empty() || !seen.insert(hash).second) {
            continue;
        }
        LogEntity entity;
        if (!st.getEntity(hash, entity)) {
            p.failure = "entity " + hash + " of version " + std::to_string(p.num) + " not found";
            return;
        }
        if (entity.enc == "delta") {
            todo.push_back(entity.base);
        }
        for (const auto& r : entity.refs) {
            todo.push_back(r.target);
        }
        if (entity.enc != "file") {
            continue;
        }
        FileBlobHandle blob = held(hash);
        if (!blob) {
            std::lock_guard<std::mutex> lock(p.token->mutex);
            if (!p.token->alive) {
                p.failure = "let go of";
                return;
            }
            blob = p.blobManager->find(hash);
        }
        if (!blob) {
            p.failure = "blob " + hash + " of version " + std::to_string(p.num) + " not found";
            return;
        }
        p.files.emplace_back(hash, std::move(blob));
    }
}

/// Whether the copy is still wanted: not let go of, the process not ending
bool stillWanted(CopyPending& p)
{
    std::lock_guard<std::mutex> lock(p.token->mutex);
    return p.token->alive && !CopyThread::ending();
}

/// The test hook (Workers/CopyDelaySeconds): the copy thread waits there,
/// mid-copy, in slices -- over as soon as the copy is let go of or the
/// process ends. False then
bool holdPending(CopyPending& p)
{
    if (!std::isfinite(p.delay) || p.delay <= 0) {
        return true;
    }
    const auto end = std::chrono::steady_clock::now()
        + std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                         std::chrono::duration<double>(std::min(p.delay, 30.0)));
    while (std::chrono::steady_clock::now() < end) {
        if (!stillWanted(p)) {
            return false;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    return stillWanted(p);
}

/// The blob files put out for the workers, on the copy thread, as
/// exportBlobs() puts them: one put out before (the same content) kept, a
/// file of its own linked, the rest written to a part file of its own and
/// renamed into place -- a blob there is whole. The token's lock is held
/// for the look, the link and the rename, never while a blob is read or
/// written; its `writing` for each blob, which is what the pool's end waits
/// for before its directory goes. The test hook holds the copy after its
/// first blob, a part file standing when it is one written
void writePending(CopyPending& p)
{
    const std::string tag = ".part-" + std::to_string(p.serial);
    bool held = false;
    auto letGo = [&p](const std::string& part) {
        if (!part.empty()) {
            std::error_code ec;
            std::filesystem::remove(std::filesystem::u8path(part), ec);
        }
        p.failure = CopyThread::ending() ? "the process ends" : "let go of";
    };
    for (auto& [hash, blob] : p.files) {
        std::lock_guard<std::mutex> one(p.token->writing);
        const std::string target = p.blobs + "/" + hash;
        std::string part;
        {
            std::lock_guard<std::mutex> lock(p.token->mutex);
            if (!p.token->alive || CopyThread::ending()) {
                letGo(part);
                return;
            }
            if (Base::FileInfo(target).exists()) {
                ++p.kept;
                continue;
            }
            // Not one of the document's folder: what another program writes
            // into that would be in the workers' copy too
            if (!blob->inPack() && !blob->inArchive() && !blob->inPlace()) {
                std::error_code ec;
                std::filesystem::create_hard_link(std::filesystem::u8path(blob->path()),
                                                  std::filesystem::u8path(target), ec);
                if (!ec) {
                    ++p.linked;
                    continue;
                }
            }
        }
        std::string bytes;
        if (!blob->read(bytes)) {
            p.failure = "blob " + hash + " could not be read";
            return;
        }
        part = target + tag;
        {
            Base::ofstream out(Base::FileInfo(part), std::ios::out | std::ios::binary);
            out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
            if (!out) {
                out.close();
                letGo(part);
                p.failure = "cannot write " + part;
                return;
            }
        }
        if (!held) {
            held = true;
            if (!holdPending(p)) {
                letGo(part);
                return;
            }
        }
        {
            std::lock_guard<std::mutex> lock(p.token->mutex);
            if (!p.token->alive || CopyThread::ending()) {
                letGo(part);
                return;
            }
            if (!Base::FileInfo(part).renameFile(target.c_str())) {
                letGo(part);
                if (!Base::FileInfo(target).exists()) {
                    p.failure = "cannot write " + target;
                    return;
                }
                p.failure.clear();
            }
        }
        ++p.written;
    }
    // None written: held before it is done, where a copy of nothing new is
    if (!held && !holdPending(p)) {
        letGo(std::string());
        return;
    }
    p.done = true;
}
}  // namespace

WorkerPool::Private::Background WorkerPool::Private::copyInBackground()
{
    // What takeCopy() makes of a version the workers read from the store;
    // anything else -- the log off, a transaction open, a saved copy -- is
    // made there, as ever (docs/WorkerProcess.md sec 105)
    if (!App::WorkerParams::getCopyInBackground() || !App::WorkerParams::getFromLog()
        || !App::WorkerParams::getReadStore()) {
        return Background::NotHere;
    }
    TransactionLog* log = doc.getTransactionLog();
    if (!log || doc.testStatus(Document::PartialDoc) || doc.testStatus(Document::Restoring)
        || doc.hasPendingTransaction() || doc.isPerformingTransaction()) {
        return Background::NotHere;
    }
    auto core = doc.getFileHistory().logCore();
    if (!core) {
        return Background::NotHere;
    }
    abandonPending("a newer one is made");
    auto p = std::make_shared<CopyPending>();
    p->clock.phases.emplace_back("why", 2.0);  // 2: a quiet move, in the background
    if (!copyDirectory(p->where)) {
        return Background::Failed;
    }
    p->blobs = root + "/blobs";
    if (!Base::FileInfo(p->blobs).createDirectories()) {
        removeTree(p->where);
        reason = "cannot make " + p->blobs;
        return Background::Failed;
    }
    p->serial = ++pendingSerial;
    p->token = std::make_shared<CopyToken>();
    p->token->context = &context;
    p->token->owner = this;
    p->blobManager = &doc.getFileBlobManager();
    p->core = core;
    p->readFrom = doc.getFileHistory().directory() + "/history/log.db";
    p->reuse = App::WorkerParams::getReuseVersion() && !unrecorded
        && !WorkerPool::anyRunsByALink(doc);
    p->branch = log->branch();
    p->head = log->head();
    p->marks = staleMarks;
    p->unrecordedMarks = unrecordedMarks;
    p->delay = App::WorkerParams::getCopyDelaySeconds();
    p->clock.mark("prepare");
    pending = p;
    // Whether a version unchanged since will do, decided on the log's own
    // thread after what it has still to write: here that wait was 5-6 s
    // after a put-in on the reporter's laptop. One found is held there and
    // then, before a later job of that thread could evict it, and under the
    // token: a let go of meanwhile finds it held and gives it back
    const bool posted = core->postReader(
        [p](TransactionStore& st, const std::function<FileBlobHandle(const std::string&)>&) mutable {
            const int64_t num = p->reuse ? reusableVersion(st, p->branch, p->head) : 0;
            if (num > 0) {
                std::lock_guard<std::mutex> lock(p->token->mutex);
                auto core = p->core.lock();
                if (p->token->alive && core) {
                    core->holdVersion(num, true);
                    p->num = num;
                    p->held = true;
                }
            }
            toGui<Private>(std::move(p), &Private::versionForPending);
        });
    if (!posted) {
        pending.reset();
        removeTree(p->where);
        return Background::NotHere;
    }
    FC_LOG(doc.getName() << ": the workers' copy " << p->serial << " made in the background");
    return Background::Started;
}

void WorkerPool::Private::versionForPending(const std::shared_ptr<CopyPending>& p)
{
    if (pending != p) {
        return;  // let go of meanwhile
    }
    p->clock.mark("bg log before");
    // The version is taken here, as takeCopy() takes it: not in the middle
    // of something, which would make it stale again or have it saved whole
    if (doc.testStatus(Document::Recomputing) || doc.testStatus(Document::Restoring)
        || doc.isPerformingTransaction() || doc.hasPendingTransaction()) {
        abandonPending("the document is busy");
        armMove();
        return;
    }
    auto core = p->core.lock();
    if (!core) {
        abandonPending("the log ended");
        return;
    }
    // One unchanged since the reader looked -- held by it there -- and the
    // design not moved since
    int64_t num = p->held && staleMarks == p->marks ? p->num : 0;
    if (num > 0) {
        FC_LOG(doc.getName() << ": the workers copy version " << num << ", unchanged since");
    }
    else {
        if (p->held) {
            // the design moved past it
            core->holdVersion(p->num, false);
            p->held = false;
        }
        Base::FlagToggler<bool> flag(copying);
        doc.commitImplicitTransaction();
        p->marks = staleMarks;
        p->unrecordedMarks = unrecordedMarks;
        num = doc._snapshotToLog("workers", "workers");
        p->clock.mark("snapshot");
        if (num <= 0) {
            reason = "no version of the log for the workers";
            abandonPending("no version of the log");
            return;
        }
        // Held from now: the log's thread cannot evict it before the
        // workers read it, nor while its blobs are put out
        core->holdVersion(num, true);
        p->held = true;
    }
    p->num = num;
    p->clock.mark("hold");
    const bool posted = core->postReader(
        // A copy of its own, not const: moved on from the log's thread
        [p = std::shared_ptr<CopyPending>(p)](
            TransactionStore& st,
            const std::function<FileBlobHandle(const std::string&)>& held) mutable {
            bool alive = false;
            {
                std::lock_guard<std::mutex> lock(p->token->mutex);
                alive = p->token->alive;
            }
            if (!alive) {
                toGui<Private>(std::move(p), &Private::installPending);
                return;
            }
            walkPending(*p, st, held);
            if (!p->failure.empty()) {
                toGui<Private>(std::move(p), &Private::installPending);
                return;
            }
            std::function<void()> job = [p = std::move(p)]() mutable {
                try {
                    writePending(*p);
                }
                catch (const std::exception& e) {
                    p->failure = e.what();
                }
                catch (...) {
                    p->failure = "unknown exception";
                }
                toGui<Private>(std::move(p), &Private::installPending);
            };
            if (!CopyThread::instance().post(std::move(job))) {
                // the process ends: run here, it finds that and gives the
                // copy back as it is
                job();
            }
        });
    if (!posted) {
        abandonPending("the log ended");
    }
}

void WorkerPool::Private::installPending(const std::shared_ptr<CopyPending>& p)
{
    if (pending != p) {
        return;  // let go of meanwhile: nothing of it is put in place
    }
    pending.reset();
    lockedFreeOfGil(p->token->mutex, [&]() {
        p->token->alive = false;  // done with: the threads have let go of it
    });
    p->clock.mark("bg walk and files");
    // Its blob handles let go of here, never on another thread
    p->files.clear();
    if (!p->done) {
        // Stale as before: the next job makes the copy, here
        ++abandonedCopies;
        if (p->held) {
            if (auto core = p->core.lock()) {
                core->holdVersion(p->num, false);
            }
        }
        oldCopies.push_back(p->where);
        pruneCopies();
        FC_LOG(doc.getName() << ": the workers' copy " << p->serial
                             << " made in the background failed: " << p->failure);
        return;
    }
    blobsLinked = p->linked;
    blobsWritten = p->written;
    blobsKept = p->kept;
    // What changed since its version was taken is not in it: stale again,
    // and moved again once quiet; and a write no row recorded since, too
    const bool staleAfter = staleMarks != p->marks;
    const bool unrecordedAfter = unrecordedMarks != p->unrecordedMarks;
    installCopy(p->where, std::string(), p->readFrom, p->num, p->seq, true, staleAfter,
                unrecordedAfter, p->clock);
    ++backgroundCopies;
    ++idleCopies;
    FC_LOG(doc.getName() << ": the workers moved to version " << version
                         << " while quiet, made in the background"
                         << (staleAfter ? " (stale again)" : ""));
    changedNotice();
}

void WorkerPool::Private::abandonPending(const char* why)
{
    if (!pending) {
        return;
    }
    auto p = std::move(pending);
    pending.reset();
    bool held = false;
    int64_t num = 0;
    // A look of the threads' at most, never a blob read or written: from
    // here they touch nothing of the pool's, and the copy is let go of where
    // they hand it back. The version the log's thread held for it, if it
    // did, is seen here
    lockedFreeOfGil(p->token->mutex, [&]() {
        p->token->alive = false;
        held = p->held;
        num = p->num;
        p->held = false;
    });
    if (held) {
        if (auto core = p->core.lock()) {
            core->holdVersion(num, false);
        }
    }
    // What the pool's end waits for before its directory goes: a blob this
    // copy's thread may still be writing in it
    copiesLetGo.erase(std::remove_if(copiesLetGo.begin(), copiesLetGo.end(),
                                     [](const std::weak_ptr<CopyToken>& t) { return t.expired(); }),
                      copiesLetGo.end());
    copiesLetGo.push_back(p->token);
    if (!p->where.empty()) {
        oldCopies.push_back(p->where);
    }
    ++abandonedCopies;
    FC_LOG(doc.getName() << ": the workers' copy " << p->serial
                         << " made in the background let go of: " << why);
}

void WorkerPool::Private::dropReached(const DocumentObject* obj, const std::string& why,
                                      const Property* prop)
{
    stale = !copy.empty();
    ++staleMarks;
    armMove();
    if (!doc.hasPendingTransaction() && !doc.isPerformingTransaction()) {
        unrecorded = true;
        ++unrecordedMarks;
    }
    // What `obj` reaches: itself and every object whose result depends on
    // it, through any link, an expression's hidden ones included -- what an
    // Animation drops its frames by. Of a change of what the view shows,
    // only what reads it (docs/WorkerProcess.md sec 17), and when nothing
    // does no job's result changes: the copy is behind, the jobs stand.
    // Otherwise looked for only if a job says what it reads
    std::set<std::string> reached;
    if (obj && prop && obj->getNameInDocument()) {
        auto objs = writeReaches(*obj, *prop);
        if (objs.empty()) {
            changedNotice();
            return;
        }
        for (auto o : objs) {
            if (o && o->getNameInDocument()) {
                reached.insert(o->getNameInDocument());
            }
        }
    }
    else if (obj) {
        const bool wanted = std::any_of(jobs.begin(), jobs.end(), [](const auto& kv) {
            return !kv.second.dropped && !kv.second.job.reads.empty();
        });
        if (wanted) {
            if (obj->getNameInDocument()) {
                reached.insert(obj->getNameInDocument());
            }
            for (auto o : obj->getInListEx(true)) {
                if (o && o->getNameInDocument()) {
                    reached.insert(o->getNameInDocument());
                }
            }
        }
    }
    std::vector<std::pair<std::function<void(Result&)>, Result>> told;
    std::vector<JobId> running;
    for (auto it = jobs.begin(); it != jobs.end();) {
        Entry& entry = it->second;
        bool hit = !entry.dropped && !entry.job.pinned
            && (!obj || entry.job.reads.empty()
                || std::any_of(entry.job.reads.begin(), entry.job.reads.end(),
                               [&](const std::string& name) { return reached.count(name) > 0; }));
        if (!hit) {
            ++it;
            continue;
        }
        Result result;
        result.id = it->first;
        result.kind = entry.job.kind;
        result.tag = entry.job.tag;
        result.status = Result::Status::Cancelled;
        result.error = why;
        auto done = std::move(entry.job.done);
        entry.job.done = nullptr;
        if (entry.running) {
            entry.dropped = true;  // its result, when it comes, is thrown away
            running.push_back(it->first);
            ++it;
        }
        else {
            const JobId id = it->first;
            it = jobs.erase(it);
            queue.erase(std::remove(queue.begin(), queue.end(), id), queue.end());
        }
        if (done) {
            told.emplace_back(std::move(done), std::move(result));
        }
    }
    endDropped(running);
    // Told once the pool is as it will be: a client may cancel or submit
    for (auto& [done, result] : told) {
        try {
            done(result);
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
        catch (std::exception& e) {
            FC_ERR("a worker job's client: " << e.what());
        }
    }
    changedNotice();
}

bool WorkerPool::Private::exportBlobs(TransactionLogCore& core, int64_t num)
{
    // Every entity the version reaches whose bytes are a file of this
    // process's blob store, which a worker cannot read: through a delta's
    // base and an attachment too
    blobs = root + "/blobs";
    if (!Base::FileInfo(blobs).createDirectories()) {
        return false;
    }
    auto& st = core.store();
    std::set<std::string> seen;
    std::vector<std::string> todo;
    for (const auto& e : st.manifest(num)) {
        todo.push_back(e.hash);
    }
    std::size_t linked = 0;
    std::size_t written = 0;
    while (!todo.empty()) {
        std::string hash = std::move(todo.back());
        todo.pop_back();
        if (hash.empty() || !seen.insert(hash).second) {
            continue;
        }
        LogEntity entity;
        if (!st.getEntity(hash, entity)) {
            return false;
        }
        if (entity.enc == "delta") {
            todo.push_back(entity.base);
        }
        for (const auto& r : entity.refs) {
            todo.push_back(r.target);
        }
        if (entity.enc != "file") {
            continue;
        }
        const std::string target = blobs + "/" + hash;
        if (Base::FileInfo(target).exists()) {
            ++blobsKept;
            continue;  // put out for an earlier copy: the same content
        }
        FileBlobHandle blob = core.heldBlob(hash);
        if (!blob) {
            blob = doc.getFileBlobManager().find(hash);
        }
        if (!blob) {
            FC_LOG(doc.getName() << ": blob " << hash << " of version " << num << " not found");
            return false;
        }
        if (!blob->inPack() && !blob->inArchive() && !blob->inPlace()) {
            // A file of its own, not one of the document's folder: the same
            // file under a second name, which stays whatever the store does
            // with its own
            std::error_code ec;
            std::filesystem::create_hard_link(blob->path(), target, ec);
            if (!ec) {
                ++linked;
                continue;
            }
        }
        std::string bytes;
        if (!blob->read(bytes)) {
            return false;
        }
        const std::string part = target + ".part";
        {
            Base::ofstream out(Base::FileInfo(part), std::ios::out | std::ios::binary);
            out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
            if (!out) {
                return false;
            }
        }
        if (!Base::FileInfo(part).renameFile(target.c_str())) {
            return false;
        }
        ++written;
    }
    FC_LOG(doc.getName() << ": version " << num << " for the workers: " << linked
                         << " blobs linked, " << written << " written");
    blobsLinked = linked;
    blobsWritten = written;
    return true;
}

void WorkerPool::Private::dropCopy()
{
    abandonPending("the copy is dropped");
    if (auto core = leased.lock()) {
        core->holdVersion(version, false);
    }
    leased.reset();
    for (auto& [where, held] : heldCopies) {
        if (auto core = held.core.lock()) {
            core->holdVersion(held.version, false);
        }
    }
    heldCopies.clear();
    store.clear();
    changed.disconnect();
    made.clear();
    copy.clear();
    proxies.clear();
    stale = false;
    unrecorded = false;
    version = 0;
    versionSeq = 0;
    if (!dir.empty()) {
        oldCopies.push_back(dir);
    }
    dir.clear();
    // Each copy once no worker is on it: one told to quit as the workers are
    // switched off still has its document open there, and clears its own
    // folder in it as it closes -- removed beside it, the two deletes met
    // (docs/WorkerProcess.md sec 108). A copy a worker is still on stays in
    // oldCopies, for the pruneCopies() after that worker has ended
    pruneCopies();
}

bool WorkerPool::Private::spawn()
{
    if (!listen()) {
        return false;
    }
    if (adopt()) {
        return true;
    }
    auto proc = std::make_unique<Proc>();
    proc->number = spawned;
    proc->log = root + "/worker" + std::to_string(spawned) + ".log";
    auto process = std::make_unique<QProcess>();
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QString::fromLatin1(ServerVariable), server->fullServerName());
    env.insert(QString::fromLatin1(TokenVariable), QString::fromStdString(token));
    process->setProcessEnvironment(env);
    // What it says goes to its log, kept with the pool for when one fails
    process->setProcessChannelMode(QProcess::MergedChannels);
    process->setStandardOutputFile(QString::fromStdString(proc->log));
    process->setStandardInputFile(QProcess::nullDevice());
    QStringList args;
    args << QStringLiteral("-u") << QString::fromStdString(root + "/user.cfg")
         << QStringLiteral("-s") << QString::fromStdString(root + "/system.cfg")
         << QStringLiteral("-c") << QStringLiteral("from freecad import worker; worker.serve()");
    Proc* raw = proc.get();
    QObject::connect(process.get(), qOverload<int, QProcess::ExitStatus>(&QProcess::finished),
                     &context, [this, raw](int, QProcess::ExitStatus) {
                         Depth guard(*this);
                         finished(*raw);
                     });
    Base::inheritOnlyOwnHandles(*process);
    process->start(QString::fromStdString(program), args);
    if (!process->waitForStarted(10000)) {
        reason = "cannot start " + program;
        unavailable = true;
        QObject::disconnect(process.get(), nullptr, &context, nullptr);
        return false;
    }
    Base::endWithThisProgram(*process);
    proc->pid = static_cast<long>(process->processId());
    proc->spawnedAt = now();
    proc->process = std::move(process);
    awaited(*proc);
    procs.push_back(std::move(proc));
    ++spawned;
    changedNotice();
    return true;
}

bool WorkerPool::Private::adopt()
{
    Standby::Taken taken;
    if (!Standby::instance().handOver(program, taken)) {
        return false;
    }
    auto proc = std::make_unique<Proc>();
    proc->number = spawned;
    proc->pid = taken.pid;
    proc->log = taken.log;
    // Its start is what it takes from here to its copy open
    proc->spawnedAt = now();
    awaited(*proc);
    proc->process = std::move(taken.process);
    proc->socket = std::move(taken.socket);
    proc->buffer = std::move(taken.buffer);
    Proc* raw = proc.get();
    QObject::connect(raw->process.get(), qOverload<int, QProcess::ExitStatus>(&QProcess::finished),
                     &context, [this, raw](int, QProcess::ExitStatus) {
                         Depth guard(*this);
                         finished(*raw);
                     });
    procs.push_back(std::move(proc));
    ++spawned;
    ++adopted;
    FC_LOG(doc.getName() << ": worker " << raw->number << " taken standing (pid " << raw->pid
                         << ")");
    // Brought to this pool's settings, which it was started before
    json setup = setupFor(*raw);
    setup["settings"] = {{"user", root + "/user.cfg"}, {"system", root + "/system.cfg"}};
    attach(*raw, std::move(setup));
    changedNotice();
    return true;
}

void WorkerPool::Private::attach(Proc& proc, json setup)
{
    Proc* raw = &proc;
    QLocalSocket* socket = proc.socket.get();
    QObject::connect(socket, &QLocalSocket::readyRead, &context, [this, raw]() {
        Depth guard(*this);
        read(*raw);
    });
    QObject::connect(socket, &QLocalSocket::disconnected, &context, [this, raw]() {
        Depth guard(*this);
        if (!raw->quitting) {
            // Gone without being told: what it was doing is not coming. A
            // process that died closed its socket on the way out: a moment
            // for it to be reaped, so that how it ended is known (sec 34)
            if (raw->process && raw->process->state() != QProcess::NotRunning) {
                raw->process->waitForFinished(1000);
            }
            kill(*raw);
        }
    });
    if (!send(*socket, setup)) {
        kill(proc);
        return;
    }
    read(proc);
}

void WorkerPool::Private::accept()
{
    while (server && server->hasPendingConnections()) {
        QLocalSocket* socket = server->nextPendingConnection();
        if (!socket) {
            break;
        }
        socket->setParent(nullptr);
        auto stranger = std::make_unique<Stranger>();
        stranger->socket.reset(socket);
        Stranger* raw = stranger.get();
        QObject::connect(socket, &QLocalSocket::readyRead, &context, [this, raw]() {
            Depth guard(*this);
            readStranger(*raw);
        });
        strangers.push_back(std::move(stranger));
        readStranger(*raw);
    }
}

void WorkerPool::Private::readStranger(Stranger& s)
{
    // Read already, inside a wait that said so: it has been told apart
    if (!s.socket) {
        return;
    }
    QByteArray bytes = s.socket->readAll();
    s.buffer.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
    json header;
    std::string body;
    int got = saysTooMuch(s.buffer) ? -1 : take(s.buffer, header, body);
    if (got == 0) {
        return;
    }
    Proc* proc = nullptr;
    if (got > 0 && saidText(header, "type") == "hello" && saidText(header, "token") == token) {
        const long pid = saidLong(header, "pid");
        for (auto& p : procs) {
            if (p->pid == pid && !p->socket && !p->over) {
                proc = p.get();
            }
        }
    }
    auto it = std::find_if(strangers.begin(), strangers.end(),
                           [&s](auto& one) { return one.get() == &s; });
    if (it == strangers.end()) {
        return;
    }
    std::unique_ptr<Stranger> held = std::move(*it);
    strangers.erase(it);
    QObject::disconnect(held->socket.get(), nullptr, &context, nullptr);
    if (!proc) {
        FC_WARN("a connection to the workers' socket that is not one of them, closed");
        held->socket->abort();
        strangersGone.push_back(std::move(held));
        return;
    }
    proc->socket = std::move(held->socket);
    proc->buffer = std::move(held->buffer);
    strangersGone.push_back(std::move(held));
    attach(*proc, setupFor(*proc));
}

void WorkerPool::Private::read(Proc& proc)
{
    if (!proc.socket) {
        return;
    }
    // Until nothing is left: a socket tells of new data once, and what came
    // while a message was handled here would sit untold. A read inside a
    // message's handling -- a client waiting in its callback -- reads on:
    // a message is taken off the buffer whole, one at a time
    while (proc.socket && !proc.over
           && (proc.socket->bytesAvailable() > 0 || !proc.buffer.empty())) {
        QByteArray bytes = proc.socket->readAll();
        proc.buffer.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
        json header;
        std::string body;
        int got = take(proc.buffer, header, body);
        if (got == 0) {
            if (proc.socket->bytesAvailable() == 0) {
                break;
            }
            continue;
        }
        if (got < 0) {
            FC_WARN("worker " << proc.number << " said what is not a message; let go");
            kill(proc);
            return;
        }
        try {
            handle(proc, header);
        }
        catch (const json::exception& e) {
            // A key of a type it is not read as: thrown here it would
            // leave through the socket's slot
            FC_WARN("worker " << proc.number << " said a message that does not read ("
                              << e.what() << "); let go");
            if (!proc.over) {
                kill(proc);
            }
            return;
        }
    }
}

void WorkerPool::Private::cannotWork(const std::string& why)
{
    Base::Console().warning("%s: %s; done in this process\n", doc.Label.getValue(), why.c_str());
    pool.stop(why, true);
}

std::string WorkerPool::Private::lackedOfOurs(const json& lacks) const
{
    auto log = doc.getTransactionLog();
    for (const auto& [hash, properties] : lacks.items()) {
        const bool ours = doc.getFileBlobManager().find(hash)
            || (log && log->store().hasEntity(hash));
        if (!ours) {
            continue;
        }
        if (!properties.is_array() || properties.empty()) {
            return "a property";
        }
        for (const auto& property : properties) {
            const std::string name = property.is_string() ? property.get<std::string>() : "";
            const auto dot = name.find('.');
            auto obj = dot != std::string::npos ? doc.getObject(name.substr(0, dot).c_str())
                                                : nullptr;
            auto prop = obj ? obj->getPropertyByName(name.substr(dot + 1).c_str()) : nullptr;
            // One this document could not read either is lost in both
            if (!prop || !prop->lostDocFile()) {
                return name.empty() ? "a property" : name;
            }
        }
    }
    return {};
}

void WorkerPool::Private::handle(Proc& proc, const json& header)
{
    proc.heardAt = now();
    const std::string type = header.value("type", "");
    if (type == "ready") {
        // Its copy lacks a file this document has (register 1280): what it
        // would make is not what the document gives, and another worker reads
        // the same copy. Where the document has no such file either, both
        // would work from the same nothing
        if (auto lacks = header.find("lacks"); lacks != header.end() && lacks->is_object()) {
            const std::string property = lackedOfOurs(*lacks);
            if (!property.empty()) {
                cannotWork("a worker's copy lacks the file of " + property);
                return;
            }
        }
        proc.resident = header.value("resident", std::size_t(0));
        resident = std::max(resident, proc.resident);
        proc.ready = true;
        if (proc.copyDir.empty() && proc.spawnedAt > 0) {
            starts.first += now() - proc.spawnedAt;
            ++starts.second;
        }
        kept += header.value("kept", 0L);
        proc.setupSeconds = header.value("seconds", 0.0);
        proc.setupAt = now();
        auto moved = header.find("moved");
        if (moved != header.end() && moved->is_boolean()) {
            // A newer copy, along the log or opened whole (sec 4)
            ++(moved->get<bool>() ? moves : reopens);
            FC_LOG(doc.getName() << ": worker " << proc.number
                                 << (moved->get<bool>() ? " moved along the log" : " reopened")
                                 << " to version " << proc.version << " in "
                                 << header.value("seconds", 0.0) << " s");
        }
        if (!proc.opening.empty()) {
            proc.opening.pop_front();
        }
        proc.copyDir = proc.nextCopyDir;
        pruneCopies();
        dispatch(proc);
        // One standing for the next worker any pool needs, started once
        // this one is up rather than beside its start (sec 69)
        Standby::instance().want(program);
        changedNotice();
    }
    else if (type == "at") {
        // Where in its job it is (sec 34): what a death is put down to
        auto it = proc.job ? jobs.find(proc.job) : jobs.end();
        if (it != jobs.end() && header.value("job", JobId(0)) == proc.job) {
            it->second.at = header.value("what", std::string());
        }
    }
    else if (type == "progress") {
        // How far its own sequence is, for the progress bar (sec 104): of
        // the copy's open (job 0) or of the job it makes. Nothing else
        // reads it; one that does not fit what the worker does now is
        // left
        const JobId job = header.value("job", JobId(0));
        const long done = std::max(0L, header.value("done", 0L));
        const long of = std::max(0L, header.value("of", 0L));
        if (job == 0 && !proc.ready) {
            proc.openDone = done;
            proc.openOf = of;
        }
        else if (job != 0 && job == proc.job) {
            auto it = jobs.find(job);
            if (it != jobs.end()) {
                it->second.done = done;
                it->second.of = of;
            }
        }
    }
    else if (type == "log") {
        // Said through its Console (sec 27): with the job it makes, said
        // here when its result is; else now
        Message m;
        if (!readMessage(header, proc.number, m)) {
            return;
        }
        auto it = proc.job ? jobs.find(proc.job) : jobs.end();
        if (it == jobs.end()) {
            if (!proc.job) {
                WorkerPool::show(m);
            }
            return;
        }
        if (it->second.dropped) {
            return;
        }
        if (it->second.messages.size() < MostMessages) {
            it->second.messages.push_back(std::move(m));
        }
        else {
            ++it->second.messagesLost;
        }
    }
    else if (type == "ids") {
        // A job ran out of the ids it was leased: more, or none (count 0),
        // and the job fails there
        json answer {{"type", "ids"}, {"first", 0}, {"count", 0}};
        ++leasesAsked;
        json range;
        if (lease(proc, range, header.value("stale", false))) {
            answer["first"] = range["first"];
            answer["count"] = range["count"];
        }
        if (proc.socket && !send(*proc.socket, answer)) {
            kill(proc);
        }
    }
    else if (type == "unfit") {
        // The copy cannot be worked on there: no worker would do better. Its
        // jobs are the clients' to do, as a job answered unfit is -- handed
        // back Cancelled, a recompute asked in the GUI was left undone, the
        // document touched (docs/WorkerProcess.md sec 72)
        const std::string why = header.value("error", std::string());
        cannotWork(why.empty() ? std::string("a worker cannot work on the document") : why);
    }
    else if (type == "result") {
        const JobId id = header.value("job", JobId(0));
        if (proc.job == id) {
            proc.job = 0;
        }
        proc.lastJob = id;
        proc.setUpSince = false;
        proc.own = json();
        proc.resident = header.value("resident", std::size_t(0));
        resident = std::max(resident, proc.resident);
        ++proc.made;
        const std::string out = outFile(id);
        auto it = jobs.find(id);
        if (it == jobs.end() || it->second.dropped) {
            if (it != jobs.end()) {
                jobs.erase(it);
            }
            Base::FileInfo(out).deleteFile();
            if (proc.writing) {
                // Its copy is where the result thrown away would have
                // brought the document
                retire(proc);
            }
            else {
                dispatch(proc);
            }
            changedNotice();
            return;
        }
        Result result;
        result.id = id;
        result.kind = it->second.job.kind;
        result.tag = it->second.job.tag;
        const bool ok = header.value("ok", false);
        const bool unfit = header.value("unfit", false);
        result.status = ok ? Result::Status::Done
                           : (unfit ? Result::Status::Unfit : Result::Status::Failed);
        result.error = header.value("error", std::string());
        auto output = header.find("output");
        if (output != header.end()) {
            result.output = output->dump();
        }
        result.seconds = header.value("seconds", 0.0);
        result.queued = it->second.sentAt - it->second.submittedAt;
        result.returned = now() - it->second.sentAt;
        result.setup = it->second.setup;
        result.resident = proc.resident;
        takeMessages(it->second, result);
        if (Base::FileInfo(out).exists()) {
            result.file = out;
        }
        if (ok) {
            auto& cost = costs[result.kind];
            cost.first += result.seconds;
            ++cost.second;
            ++done;
            failedInRow = 0;
        }
        else if (!unfit) {
            ++failed;
            ++failedInRow;
            FC_LOG(doc.getName() << ": worker " << proc.number << " failed job " << id << " ("
                                 << result.kind << "): " << result.error);
        }
        deliver(id, result);
        if (failedInRow >= 3) {
            pool.stop("the workers fail: " + result.error);
            return;
        }
        pruneCopies();
        dispatch(proc);
        grow();
        changedNotice();
    }
}

void WorkerPool::Private::deliver(JobId id, Result& result)
{
    auto it = jobs.find(id);
    if (it == jobs.end()) {
        return;
    }
    auto done = std::move(it->second.job.done);
    jobs.erase(it);
    queue.erase(std::remove(queue.begin(), queue.end(), id), queue.end());
    if (done) {
        try {
            done(result);
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
        catch (std::exception& e) {
            FC_ERR("a worker job's client: " << e.what());
        }
    }
    if (!result.file.empty()) {
        Base::FileInfo(result.file).deleteFile();
    }
    // What its worker said, unless the client took it: not for one done
    // here instead, or not wanted (Result::messages)
    if (result.status == Result::Status::Done || result.status == Result::Status::Failed) {
        for (auto& m : result.messages) {
            WorkerPool::show(m);
        }
    }
}

void WorkerPool::show(const Message& m)
{
    const std::string worker = "worker " + std::to_string(m.worker);
    const std::string notifier = m.notifier.empty() ? worker : m.notifier + " (" + worker + ")";
    switch (m.level) {
        case Base::LogStyle::Warning:
            showAs<Base::LogStyle::Warning>(m, notifier);
            break;
        case Base::LogStyle::Message:
            showAs<Base::LogStyle::Message>(m, notifier);
            break;
        case Base::LogStyle::Error:
            showAs<Base::LogStyle::Error>(m, notifier);
            break;
        case Base::LogStyle::Log:
            showAs<Base::LogStyle::Log>(m, notifier);
            break;
        case Base::LogStyle::Critical:
            showAs<Base::LogStyle::Critical>(m, notifier);
            break;
        case Base::LogStyle::Notification:
            showAs<Base::LogStyle::Notification>(m, notifier);
            break;
    }
}

WorkerPool::Private::Proc* WorkerPool::Private::making(JobId id) const
{
    for (auto& proc : procs) {
        if (proc->job == id) {
            return proc.get();
        }
    }
    return nullptr;
}

void WorkerPool::Private::kill(Proc& proc)
{
    // Being ended already: not killed by the pool, which would leave its
    // crash unread
    if (proc.over || proc.ending) {
        return;
    }
    if (proc.process && proc.process->state() != QProcess::NotRunning) {
        QObject::disconnect(proc.process.get(), nullptr, &context, nullptr);
        proc.killed = true;
        proc.process->kill();
        proc.process->waitForFinished(2000);
    }
    finished(proc);
}

void WorkerPool::Private::endDropped(const std::vector<JobId>& ids)
{
    if (ids.empty() || !App::WorkerParams::getEndDropped()) {
        return;
    }
    const double after = endAfter();
    bool any = false;
    for (JobId id : ids) {
        Proc* proc = making(id);
        if (!proc || proc->over || proc->quitting) {
            continue;
        }
        const double ran = now() - proc->began;
        if (ran < after) {
            continue;
        }
        auto it = jobs.find(id);
        const std::string kind = it != jobs.end() ? it->second.job.kind : std::string();
        FC_LOG(doc.getName() << ": worker " << proc->number << " ended, its job " << id << " ("
                             << kind << ") dropped after " << ran << " s");
        proc->quitting = true;  // not a failure: finished() says nothing of it
        ++ended;
        any = true;
        kill(*proc);
    }
    if (any) {
        grow();
    }
}

std::string WorkerPool::Private::endedHow(const Proc& proc)
{
    if (proc.killed) {
        return "ended by the pool";
    }
    if (!proc.process || proc.process->state() != QProcess::NotRunning) {
        return "gone";
    }
    const int code = proc.process->exitCode();
    if (proc.process->exitStatus() == QProcess::CrashExit) {
#ifdef FC_OS_WIN32
        std::ostringstream ss;
        ss << "crashed (0x" << std::hex << static_cast<unsigned int>(code) << ")";
        return ss.str();
#else
        // On a crash QProcess has the signal as the exit code
        std::string how = "crashed (signal " + std::to_string(code);
        if (const char* name = strsignal(code)) {
            // macOS ends it in the number: "Segmentation fault: 11"
            std::string text = name;
            const auto colon = text.find(':');
            how += ": " + text.substr(0, colon);
        }
        return how + ")";
#endif
    }
    return "exited with code " + std::to_string(code);
}

std::string WorkerPool::Private::crashOf(const Proc& proc, JobId job, std::string& how,
                                        std::string& crashLog)
{
    const std::string& path = proc.log;
    std::string log;
    {
        Base::ifstream in(Base::FileInfo(path), std::ios::in | std::ios::binary);
        if (!in) {
            return {};
        }
        std::ostringstream all;
        all << in.rdbuf();
        log = all.str();
    }
    WorkerCrash::Report report = WorkerCrash::read(log);
    if (!report.found) {
        return {};
    }
    // Ended by its handler, not killed by the signal: it says which
    how = "crashed (" + WorkerCrash::signalName(report.signal) + ")";
#ifdef FC_OS_WIN32
    // An exception is told by its code there, as endedHow() does (sec 41)
    if (report.code) {
        std::ostringstream ss;
        ss << "crashed (0x" << std::hex << static_cast<unsigned int>(report.code) << ")";
        how = ss.str();
    }
#endif
    std::string kind;
    auto it = jobs.find(job);
    if (it != jobs.end()) {
        kind = it->second.job.kind;
    }
    std::ostringstream title;
    title << doc.getName() << ": worker " << proc.number << " (pid " << proc.pid
          << ") crashed making job " << job << " (" << kind << ")";
    const std::string stack = WorkerCrash::text(report);
    {
        Base::CrashLog::Entry entry(Base::CrashLog::Severity::Caught, title.str());
        entry.line(stack);
    }
    crashLog = Base::CrashLog::fileName();
    FC_LOG(title.str() << "\n" << stack);
    // The frames' lines take the tools seconds: found away from here, and
    // put in the log when they are
    if (App::WorkerParams::getCrashLines()) {
        if (QThreadPool* threads = QThreadPool::globalInstance()) {
            std::string again = title.str() + ", the frames with their lines";
            threads->start([report, again]() mutable {
                if (App::isShuttingDown()) {
                    return;
                }
                WorkerCrash::resolveLines(report);
                bool any = false;
                for (auto& f : report.frames) {
                    any = any || !f.line.empty();
                }
                if (any && !App::isShuttingDown()) {
                    Base::CrashLog::Entry entry(Base::CrashLog::Severity::Caught, again);
                    entry.line(WorkerCrash::text(report));
                }
            });
        }
    }
    return stack;
}

void WorkerPool::Private::finished(Proc& proc)
{
    if (proc.over || proc.ending) {
        return;
    }
    // The waits below deliver the socket's signals: its `disconnected`
    // ends it (kill()), which would run all of this inside this, and leave
    // this one to count a worker gone with no job as one that failed
    proc.ending = true;
    // The process reaped before its socket was read: what it said last is
    // still with the system. A worker its crash handler ends goes at once,
    // and its last `at` came after the process's end (sec 35)
    if (proc.socket && proc.socket->state() == QLocalSocket::ConnectedState) {
        for (int i = 0; i < 100 && proc.socket->waitForReadyRead(10); ++i) {
        }
    }
    // What it said before it went
    read(proc);
    proc.over = true;
    proc.ready = false;
    if (proc.socket) {
        QObject::disconnect(proc.socket.get(), nullptr, &context, nullptr);
    }
    if (proc.process) {
        QObject::disconnect(proc.process.get(), nullptr, &context, nullptr);
    }
    const JobId lost = proc.job;
    proc.job = 0;
    // Where in the job it died: a death in an object's execute() is that
    // object's, not the workers' (sec 34)
    bool inObject = false;
    if (lost) {
        auto it = jobs.find(lost);
        inObject = it != jobs.end() && !it->second.at.empty();
    }
    // How it ended, for the job it was making: the socket may say it went
    // before the process is reaped, which is a moment away
    std::string how;
    if (lost && proc.process) {
        if (proc.process->state() != QProcess::NotRunning) {
            proc.process->waitForFinished(2000);
        }
        how = endedHow(proc);
    }
    std::string stack;
    std::string crashLog;
    if (lost && !proc.killed) {
        stack = crashOf(proc, lost, how, crashLog);
    }
    if (!proc.process || proc.process->state() == QProcess::NotRunning) {
        removeLeftovers(proc.pid);
    }
    for (auto it = procs.begin(); it != procs.end(); ++it) {
        if (it->get() == &proc) {
            gone.push_back(std::move(*it));  // not deleted inside its own signal
            procs.erase(it);
            break;
        }
    }
    const bool quiet = proc.quitting;
    if (lost) {
        Base::FileInfo(outFile(lost)).deleteFile();
        auto it = jobs.find(lost);
        if (it != jobs.end()) {
            it->second.running = false;
            it->second.diedAt.push_back(it->second.at);
            it->second.at.clear();
            it->second.how = how;
            it->second.stack = stack;
            it->second.crashLog = crashLog;
            if (it->second.dropped) {
                jobs.erase(it);
            }
            else if (++it->second.tries < 2 && !it->second.job.once
                     && (!it->second.job.pinned || it->second.copyDir == dir)) {
                // Once more, first in line: the death may not be the job's.
                // A pinned one only while its copy is the one standing. Not
                // one a client is waiting for in claim(): it does that one
                // itself, and no other worker is to start it meanwhile
                if (lost != claiming) {
                    queue.push_front(lost);
                }
            }
            else {
                ++failed;
                Result result;
                result.id = lost;
                result.kind = it->second.job.kind;
                result.tag = it->second.job.tag;
                result.status = Result::Status::Failed;
                result.error = "its worker died over it";
                if (!how.empty()) {
                    result.error += " (" + how + ")";
                }
                if (!it->second.diedAt.back().empty()) {
                    result.error += ", at " + it->second.diedAt.back();
                }
                if (!crashLog.empty()) {
                    result.error += "; what was on its stack is in " + crashLog;
                }
                takeMessages(it->second, result);
                result.died = true;
                result.diedAt = it->second.diedAt;
                result.how = how;
                result.stack = stack;
                result.crashLog = crashLog;
                deliver(lost, result);
            }
        }
    }
    if (!quiet) {
        FC_LOG(doc.getName() << ": worker " << proc.number << " (pid " << proc.pid << ") ended"
                             << (lost ? " in the middle of a job" : ""));
        if (!inObject && ++failedInRow >= 3) {
            pool.stop("the workers exited");
            return;
        }
    }
    pruneCopies();
    // Work left and nobody to do it
    if (!copy.empty() && procs.empty() && !queue.empty()) {
        if (!spawn()) {
            pool.stop(reason);
            return;
        }
    }
    else if (!copy.empty() && !queue.empty()) {
        // The job it died over is queued again: offered to one standing
        // idle now, not when the idle timer next looks
        std::vector<Proc*> list;
        for (auto& other : procs) {
            list.push_back(other.get());
        }
        for (auto other : list) {
            if (queue.empty()) {
                break;
            }
            if (!other->over) {
                dispatch(*other);
            }
        }
    }
    changedNotice();
}

void WorkerPool::Private::dispatch(Proc& proc)
{
    // Not one that is ending (finished() reads what it said last before it
    // is over): a job sent to it would be counted as one it died over
    if (copy.empty() || !proc.ready || proc.job || proc.quitting || proc.over || proc.ending
        || !proc.socket) {
        return;
    }
    for (auto at = queue.begin(); at != queue.end();) {
        const JobId id = *at;
        auto it = jobs.find(id);
        if (it == jobs.end() || it->second.running) {
            at = queue.erase(at);
            continue;
        }
        if (it->second.job.pinned && it->second.copyDir != proc.nextCopyDir) {
            // Made on its own copy only, which this worker is not on
            ++at;
            continue;
        }
        queue.erase(at);
        json inputs = json::parse(it->second.job.inputs, nullptr, false);
        if (inputs.is_discarded()) {
            Result result;
            result.id = id;
            result.kind = it->second.job.kind;
            result.tag = it->second.job.tag;
            result.error = "its inputs are not JSON";
            ++failed;
            deliver(id, result);
            at = queue.begin();
            continue;
        }
        sendJob(proc, id);
        return;
    }
    // Nothing for it: let go of it once it has been idle long enough
    if (!proc.idleSince) {
        proc.idleSince = now();
    }
    // Workers switched off while it worked: it goes now, and the copy
    // once nothing else runs
    if (!supported()) {
        switchedOff();
        return;
    }
    const double idle = idleSeconds();
    if (idle <= 0) {
        checkIdle();
    }
    else if (!idleTimer.isActive()) {
        idleTimer.start(timerMs(idle) + 50);
    }
}

void WorkerPool::Private::sendJob(Proc& proc, JobId id)
{
    auto it = jobs.find(id);
    if (it == jobs.end()) {
        return;
    }
    json inputs = json::parse(it->second.job.inputs, nullptr, false);
    json header {{"type", "job"},
                 {"job", id},
                 {"kind", it->second.job.kind},
                 {"inputs", inputs},
                 {"module", it->second.job.module},
                 {"out", outFile(id)}};
    // A grant given or taken back since it was last told reaches it
    // before the job does: a job it runs is never decided by an answer
    // this process no longer gives
    std::string security = ExpressionSecurity::Runtime::instance().exportState();
    const bool told = security != proc.security;
    if (told) {
        header["security"] = security;
    }
    // The signs lengths are written with here, which follow the program's
    // setting: a label it makes says 2,25 mm where this process would
    if (const auto signs = Base::toldNumberSigns()) {
        header["numbers"] = {{"language", signs->language},
                             {"decimal", signs->decimal},
                             {"group", signs->group}};
    }
    // One too big to go fails here, its worker not told it and kept for
    // the next: sent, it would have ended the worker, and the job gone to
    // another to end that too, a death over nothing it did (sec 80)
    std::string why;
    const QByteArray bytes = message(header, std::string(), &why);
    if (bytes.isEmpty()) {
        ++failed;
        Result result;
        result.id = id;
        result.kind = it->second.job.kind;
        result.tag = it->second.job.tag;
        result.status = Result::Status::Failed;
        result.error = "the job is " + why + "; not sent to a worker";
        FC_LOG(doc.getName() << ": " << result.error);
        takeMessages(it->second, result);
        deliver(id, result);
        changedNotice();
        dispatch(proc);
        return;
    }
    if (told) {
        proc.security = std::move(security);
    }
    it->second.running = true;
    it->second.sentAt = now();
    it->second.done = 0;
    it->second.of = 0;
    it->second.setup = proc.setupSeconds > 0 && proc.setupAt >= it->second.submittedAt
        ? proc.setupSeconds
        : 0;
    proc.job = id;
    proc.writing = it->second.job.writes;
    proc.began = it->second.sentAt;
    proc.idleSince = 0;
    proc.keptOpen = false;
    if (!send(*proc.socket, bytes)) {
        kill(proc);
    }
}

bool WorkerPool::Private::keepPinned(
    const std::string& was, std::vector<std::pair<std::function<void(Result&)>, Result>>& told)
{
    bool there = false;
    for (const auto& kv : jobs) {
        if (kv.second.job.pinned && kv.second.running && kv.second.copyDir == was) {
            there = true;
        }
    }
    const std::deque<JobId> waiting = queue;
    for (JobId id : waiting) {
        auto it = jobs.find(id);
        if (it == jobs.end() || it->second.running || !it->second.job.pinned
            || it->second.copyDir != was) {
            continue;
        }
        // A worker on that copy, or told to open it, with nothing to do: the
        // job goes before the word to move, and is made there
        Proc* free = nullptr;
        for (auto& proc : procs) {
            if (!proc->over && !proc->quitting && proc->socket && !proc->job
                && proc->nextCopyDir == was) {
                free = proc.get();
                break;
            }
        }
        if (free) {
            queue.erase(std::remove(queue.begin(), queue.end(), id), queue.end());
            sendJob(*free, id);
            if (jobs.count(id) && jobs[id].running) {
                there = true;
            }
            continue;
        }
        Result result;
        result.id = id;
        result.kind = it->second.job.kind;
        result.tag = it->second.job.tag;
        result.status = Result::Status::Cancelled;
        result.error = "the design changed before a worker could make it";
        auto done = std::move(it->second.job.done);
        jobs.erase(it);
        queue.erase(std::remove(queue.begin(), queue.end(), id), queue.end());
        if (done) {
            told.emplace_back(std::move(done), std::move(result));
        }
    }
    return there;
}

void WorkerPool::Private::checkIdle()
{
    const double idle = idleSeconds();
    const double t = now();
    double soonest = -1;
    std::vector<Proc*> list;
    for (auto& proc : procs) {
        list.push_back(proc.get());
    }
    for (auto proc : list) {
        if (!proc->ready || proc->job || proc->quitting || !proc->idleSince) {
            continue;
        }
        if (proc->keptOpen && queue.empty()) {
            continue;  // let go of by checkMemory(), or taken by a job
        }
        const double left = proc->idleSince + idle - t;
        if (left <= 0 || !queue.empty()) {
            if (!queue.empty()) {
                dispatch(*proc);
                continue;
            }
            // The pool's last worker, with its copy open, kept for the next
            // job while memory allows (sec 70): the next one would open the
            // copy again. Not with IdleSeconds 0, which asks for none idle
            const bool last = std::none_of(procs.begin(), procs.end(), [proc](auto& other) {
                return other.get() != proc && !other->over && !other->quitting;
            });
            std::string why;
            if (last && idle > 0 && proc->socket && keepOpenAllowed(&why)) {
                proc->keptOpen = true;
                ++keptOpen;
                FC_LOG(doc.getName() << ": worker " << proc->number << " kept, its copy open");
                watchMemory();
                changedNotice();
                continue;
            }
            if (last && idle > 0 && !why.empty()) {
                FC_LOG(doc.getName() << ": worker " << proc->number << " not kept: " << why);
            }
            // It goes, and its memory with it
            proc->quitting = true;
            awaited(*proc);
            if (proc->socket) {
                send(*proc->socket, json {{"type", "quit"}});
            }
            changedNotice();
        }
        else if (soonest < 0 || left < soonest) {
            soonest = left;
        }
    }
    if (soonest >= 0) {
        idleTimer.start(timerMs(soonest) + 50);
    }
}

void WorkerPool::Private::retire(Proc& proc)
{
    if (proc.over || proc.quitting) {
        return;
    }
    FC_LOG(doc.getName() << ": worker " << proc.number
                         << " let go of, its copy ahead of the document");
    ++spoiledCount;
    proc.keptOpen = false;
    proc.quitting = true;
    awaited(proc);
    if (!proc.socket || !send(*proc.socket, json {{"type", "quit"}})) {
        kill(proc);
    }
    changedNotice();
}

void WorkerPool::Private::awaited(Proc& proc)
{
    proc.heardAt = now();
    if (!stallTimer.isActive()) {
        stallTimer.start(1000);
    }
}

void WorkerPool::Private::checkStalled()
{
    const double ready = WorkerPool::readySeconds();
    const double quit = App::WorkerParams::getQuitSeconds();
    const double t = now();
    bool any = false;
    std::vector<Proc*> list;
    for (auto& proc : procs) {
        list.push_back(proc.get());
    }
    for (auto proc : list) {
        // In a job: it answers after it, and the job's time is its own
        if (proc->over || proc->job || (proc->ready && !proc->quitting)) {
            continue;
        }
        const double most = proc->quitting ? quit : ready;
        if (most <= 0 || !proc->heardAt) {
            continue;
        }
        if (t - proc->heardAt < most) {
            any = true;
            continue;
        }
        // The queue stands behind it: no other is started while one is
        // not ready, or is going (grow())
        FC_WARN(doc.getName() << ": worker " << proc->number << " (pid " << proc->pid << ") "
                              << (proc->quitting ? "did not end" : "was not ready") << " in "
                              << static_cast<int>(most) << " s, ended");
        ++stalled;
        kill(*proc);
    }
    if (!any) {
        stallTimer.stop();
    }
    else if (!stallTimer.isActive()) {
        stallTimer.start(1000);
    }
}

bool WorkerPool::Private::roomForAnother() const
{
    if (copy.empty() || static_cast<int>(procs.size()) >= limit) {
        return false;
    }
    // One at a time, and once each has done a job: then what one holds is
    // known, and the memory left says whether another fits
    std::size_t biggest = 0;
    for (auto& proc : procs) {
        if (!proc->made || proc->quitting) {
            return false;
        }
        biggest = std::max(biggest, proc->resident);
    }
    if (!biggest) {
        return false;
    }
    const std::size_t total = Base::totalMemory();
    const std::size_t reserve = std::max<std::size_t>(std::size_t(1) << 30, total / 7);
    const std::size_t available = Base::availableMemory();
    const std::size_t need = biggest + biggest / 4;
    if (available) {
        return available >= reserve + need;
    }
    return !total || (procs.size() + 1) * biggest <= total / 2;
}

void WorkerPool::Private::grow()
{
    if (copy.empty() || queue.empty()) {
        return;
    }
    // With a client taking the results as they come, another worker only
    // when it had to wait for one or do one itself; with none, when there
    // are more jobs, running and queued, than workers -- a recompute split
    // in two has one running and one waiting (docs/WorkerProcess.md sec 42)
    std::size_t running = 0;
    for (auto& proc : procs) {
        running += proc->job ? 1 : 0;
    }
    if (consuming() ? !starved : queue.size() + running <= procs.size()) {
        return;
    }
    if (!roomForAnother()) {
        return;
    }
    starved = false;
    if (!spawn()) {
        FC_LOG(doc.getName() << ": " << reason);
    }
}

namespace
{
QTimer*& memoryTimer()
{
    static QTimer* timer = nullptr;  // never deleted: it may fire as the pools go
    return timer;
}
double lastMemoryCheck = 0;
}  // namespace

void WorkerPool::Private::checkMemoryDue()
{
    QTimer* timer = memoryTimer();
    if (timer && timer->isActive() && now() - lastMemoryCheck >= timer->interval() / 1000.0) {
        checkMemory();
    }
}

void WorkerPool::Private::watchMemory()
{
    QTimer*& timer = memoryTimer();
    if (!timer) {
        if (!QCoreApplication::instance()) {
            return;
        }
        timer = new QTimer();
        QObject::connect(timer, &QTimer::timeout, [] { checkMemory(); });
    }
    const double seconds = std::max(0.05, App::WorkerParams::getKeepOpenCheckSeconds());
    timer->setInterval(timerMs(seconds));
    if (!timer->isActive()) {
        timer->start();
    }
}

void WorkerPool::Private::checkMemory()
{
    lastMemoryCheck = now();
    // The one kept longest, across the pools: one let go of each look, so
    // what memory a first gives back is seen before the next goes
    Proc* oldest = nullptr;
    Private* owner = nullptr;
    int count = 0;
    for (auto& kv : pools()) {
        Private& d = *kv.second->d;
        for (auto& proc : d.procs) {
            if (!proc->keptOpen || proc->quitting || proc->over || proc->job) {
                continue;
            }
            ++count;
            if (!oldest || proc->idleSince < oldest->idleSince) {
                oldest = proc.get();
                owner = &d;
            }
        }
    }
    QTimer* timer = memoryTimer();
    if (!count) {
        if (timer) {
            timer->stop();
        }
        return;
    }
    std::string why;
    if (keepOpenAllowed(&why)) {
        return;
    }
    Depth guard(*owner, true);  // a timer of its own, no socket's signal
    oldest->keptOpen = false;
    oldest->quitting = true;
    owner->awaited(*oldest);
    ++owner->letGo;
    FC_LOG(owner->doc.getName() << ": worker " << oldest->number << " let go of: " << why);
    if (oldest->socket) {
        send(*oldest->socket, json {{"type", "quit"}});
    }
    owner->changedNotice();
    if (count == 1 && timer) {
        timer->stop();
    }
}

// --------------------------------------------------------------------------

WorkerPool::WorkerPool(Document& doc)
    : d(std::make_unique<Private>(*this, doc))
{
    d->idleTimer.setSingleShot(true);
    QObject::connect(&d->idleTimer, &QTimer::timeout, &d->context, [this]() {
        Private::Depth guard(*d, true);  // a timer of its own, no socket's signal
        d->checkIdle();
    });
    QObject::connect(&d->stallTimer, &QTimer::timeout, &d->context, [this]() {
        Private::Depth guard(*d, true);
        d->checkStalled();
    });
    d->moveTimer.setSingleShot(true);
    QObject::connect(&d->moveTimer, &QTimer::timeout, &d->context, [this]() {
        Private::Depth guard(*d, true);
        d->moveWhenIdle();
    });
    // The class's signal, after its values are current (docs/ParamThreads.md
    // sec 5): supported() reads them
    d->switchWatch = WorkerParams::signalParamChanged().connect([this](const char* name) {
        if (name && std::strcmp(name, "Enabled") == 0 && !supported()) {
            // Nothing thrown out of here: it would end the signal's call of
            // the listeners after this one -- the standby's retire among
            // them, which a throw from dropCopy() once kept standing
            // (docs/WorkerProcess.md sec 108)
            try {
                Private::Depth guard(*d, true);
                d->switchedOff();
                if (App::WorkerParams::getSwitchOffFault()) {
                    THROWM(Base::RuntimeError, "a failure made for a test (SwitchOffFault)");
                }
            }
            catch (const Base::Exception& e) {
                FC_ERR(d->doc.getName() << ": workers switched off: " << e.what());
            }
            catch (const std::exception& e) {
                FC_ERR(d->doc.getName() << ": workers switched off: " << e.what());
            }
        }
    });
}

WorkerPool::~WorkerPool()
{
    // No client is told: the document, and they, are going
    for (auto& proc : d->procs) {
        if (proc->socket) {
            QObject::disconnect(proc->socket.get(), nullptr, &d->context, nullptr);
        }
        if (proc->process) {
            QObject::disconnect(proc->process.get(), nullptr, &d->context, nullptr);
            if (proc->process->state() != QProcess::NotRunning) {
                proc->process->kill();
                proc->process->waitForFinished(2000);
            }
            if (proc->process->state() == QProcess::NotRunning) {
                removeLeftovers(proc->pid);
            }
        }
    }
    d->procs.clear();
    d->strangers.clear();
    d->jobs.clear();
    d->dropCopy();
    // A copy made in the background and let go of may have a blob being
    // written in the directory: that one is finished first, a blob's time
    // at most (the next one sees the copy let go of), so the directory goes
    // whole (docs/WorkerProcess.md sec 105)
    for (auto& weak : d->copiesLetGo) {
        if (auto token = weak.lock()) {
            lockedFreeOfGil(token->writing, []() {});
        }
    }
    d->copiesLetGo.clear();
    if (!d->root.empty() && !App::WorkerParams::getKeepJob()) {
        removeTree(d->root);
    }
    keptResults().erase(this);
}

WorkerPool* WorkerPool::of(Document& doc, bool create)
{
    auto& map = pools();
    auto it = map.find(&doc);
    if (it != map.end()) {
        return it->second.get();
    }
    if (!create) {
        return nullptr;
    }
    static bool watching = false;
    if (!watching) {
        watching = true;
        GetApplication().signalDeleteDocument.connect([](const Document& d) {
            pools().erase(&d);
            // No pool left to take it: its memory back (sec 69)
            if (pools().empty()) {
                Standby::stopAny();
            }
        });
    }
    auto pool = std::unique_ptr<WorkerPool>(new WorkerPool(doc));
    auto raw = pool.get();
    map[&doc] = std::move(pool);
    return raw;
}

bool WorkerPool::supported(std::string* why)
{
#if defined(__EMSCRIPTEN__)
    if (why) {
        *why = "this build runs no processes";
    }
    return false;
#else
    // The master switch (Preferences/Workers: Enabled, the status bar's
    // worker button): off, no work goes to a worker process, whatever each
    // command's own switch says (docs/WorkerProcess.md sec 106)
    if (!App::WorkerParams::getEnabled()) {
        if (why) {
            *why = "workers are switched off (Enabled of Preferences/Workers)";
        }
        return false;
    }
    if (App::WorkerParams::getWorkers() == 0) {
        if (why) {
            *why = "workers are off (Workers of Preferences/Workers)";
        }
        return false;
    }
    return true;
#endif
}

std::size_t WorkerPool::residentBytes()
{
#if defined(__APPLE__)
    task_vm_info_data_t info {};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, reinterpret_cast<task_info_t>(&info), &count)
        == KERN_SUCCESS) {
        return static_cast<std::size_t>(info.phys_footprint);
    }
    return 0;
#elif defined(_WIN32)
    PROCESS_MEMORY_COUNTERS_EX counters {};
    if (GetProcessMemoryInfo(GetCurrentProcess(),
                             reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&counters),
                             sizeof(counters))) {
        return static_cast<std::size_t>(counters.WorkingSetSize);
    }
    return 0;
#else
    std::size_t pages = 0;
    std::size_t resident = 0;
    if (std::FILE* f = std::fopen("/proc/self/statm", "r")) {
        if (std::fscanf(f, "%zu %zu", &pages, &resident) != 2) {
            resident = 0;
        }
        std::fclose(f);
    }
    return resident * static_cast<std::size_t>(sysconf(_SC_PAGE_SIZE));
#endif
}

bool WorkerPool::start()
{
    Private::Depth guard(*d, true);
    d->unavailable = false;
    // No worker for anything -- off, no program, no socket, no process --
    // which the work done here instead says to nobody (sec 89)
    auto unavailable = [this]() {
        if (d->unavailable) {
            signalUnavailable(d->reason);
        }
        return false;
    };
    if (!supported(&d->reason)) {
        d->unavailable = true;
        return unavailable();
    }
    d->limit = workerLimit();
    if (!d->takeCopy()) {
        if (started()) {
            // A newer copy could not be had: the one standing is not the
            // design, and nothing more is made on it
            const std::string why = d->reason;
            stop(why);
        }
        return unavailable();
    }
    if (d->procs.empty() && !d->spawn()) {
        d->dropCopy();
        return unavailable();
    }
    return true;
}

bool WorkerPool::started() const
{
    return !d->copy.empty();
}

int WorkerPool::standingFree() const
{
    if (d->copy.empty()) {
        return 0;
    }
    if (d->procs.empty()) {
        return 1;
    }
    // Free for a job now: up -- it has opened a copy once, so a move to a
    // newer one, which an edit sends it as the recompute is asked for, is
    // all it has to do first -- and idle. One still starting is not
    // counted on: what is left of its start is not known (sec 83). One
    // told to go is not either
    int free = 0;
    for (auto& proc : d->procs) {
        if (!proc->copyDir.empty() && !proc->job && !proc->quitting && !proc->over) {
            ++free;
        }
    }
    free = std::max(0, free - static_cast<int>(d->queue.size()));
    return std::clamp(free, 1, std::max(1, d->limit));
}

bool WorkerPool::startsAnother() const
{
    // The one grow() would start for jobs left waiting.  For a client
    // taking results as they come, grow() waits until it had to wait, so
    // that one is not counted on
    return !d->copy.empty() && !d->procs.empty() && (!d->consuming() || d->starved)
        && d->roomForAnother();
}

int WorkerPool::sideBySide() const
{
    if (d->copy.empty()) {
        return 0;
    }
    return std::min(standingFree() + (startsAnother() ? 1 : 0), std::max(1, d->limit));
}

WorkerPool::JobId WorkerPool::submit(Job job)
{
    Private::Depth guard(*d, true);
    if (d->copy.empty()) {
        return 0;
    }
    // The design changed since the copy: a new one, the workers moved to it
    if (d->stale && !d->takeCopy()) {
        const std::string why = d->reason;
        stop(why);
        return 0;
    }
    const JobId id = d->next++;
    Private::Entry entry;
    entry.job = std::move(job);
    entry.copyDir = d->dir;
    entry.submittedAt = now();
    d->jobs.emplace(id, std::move(entry));
    d->queue.push_back(id);
    if (d->procs.empty() && !d->spawn()) {
        d->jobs.erase(id);
        d->queue.pop_back();
        return 0;
    }
    std::vector<Private::Proc*> list;
    for (auto& proc : d->procs) {
        list.push_back(proc.get());
    }
    for (auto proc : list) {
        d->dispatch(*proc);
    }
    d->grow();
    return id;
}

WorkerPool::State WorkerPool::state(JobId id) const
{
    auto it = d->jobs.find(id);
    if (it == d->jobs.end() || it->second.dropped) {
        return State::Unknown;
    }
    return it->second.running ? State::Running : State::Queued;
}

std::string WorkerPool::privateDirectory(const std::string& kind, const std::string& what)
{
    namespace fs = std::filesystem;
    std::string base = Application::getTempPath();
    if (!base.empty() && base.back() != '/' && base.back() != '\\') {
        base += '/';
    }
    // Asked from the helpers' threads too (ServiceWorkers)
    static std::once_flag swept;
    std::call_once(swept, [&base] { sweepPrivateDirectories(base); });
    for (int tries = 0; tries < 8; ++tries) {
        const std::string dir = base + kind + "-"
            + std::to_string(QCoreApplication::applicationPid()) + "-" + what + "-"
            + randomToken().substr(0, 8);
        std::error_code ec;
        // False for one that is there already, whoever made it: not used
        if (!fs::create_directory(fs::u8path(dir), ec) || ec) {
            continue;
        }
        fs::permissions(fs::u8path(dir), fs::perms::owner_all, fs::perm_options::replace, ec);
        return dir;
    }
    return {};
}

WorkerPool::Claim WorkerPool::claim(JobId id, Result* death)
{
    Private::Depth guard(*d, true);
    poll(0);
    auto it = d->jobs.find(id);
    if (it == d->jobs.end() || it->second.dropped) {
        return Claim::Unknown;
    }
    d->lastClaim = now();
    if (!it->second.running) {
        // Wanted before a worker got to it: the client does it
        d->jobs.erase(it);
        d->queue.erase(std::remove(d->queue.begin(), d->queue.end(), id), d->queue.end());
        if (!d->procs.empty()) {
            d->starved = true;
            d->grow();
        }
        return Claim::Yours;
    }
    d->starved = true;
    d->grow();
    Private::Proc* proc = d->making(id);
    if (!proc) {
        return Claim::Unknown;
    }
    struct Claiming
    {
        JobId& slot;
        JobId was;
        ~Claiming() { slot = was; }
    } claiming {d->claiming, d->claiming};
    d->claiming = id;
    // Waited for: it is on its way, and nearer done than one begun here.
    // Not for ever: a worker that hangs is let go and the client does it
    const std::string kind = it->second.job.kind;
    const double most = std::max(30.0, 20.0 * d->meanCost(kind));
    const double began = now();
    while (!proc->over && proc->job == id) {
        d->read(*proc);
        if (proc->over || proc->job != id) {
            break;
        }
        // The others are not kept waiting for their next job meanwhile.
        // Over a copy of the list: one of them ending, or its result
        // starting another worker, changes `procs` inside the wait (`gone`
        // keeps the ended ones until this returns)
        std::vector<Private::Proc*> others;
        for (auto& other : d->procs) {
            if (other.get() != proc) {
                others.push_back(other.get());
            }
        }
        for (auto other : others) {
            if (!other->over && other->socket && other->socket->waitForReadyRead(0)
                && !other->over) {
                d->read(*other);
            }
        }
        if (d->server && noEventLoop()) {
            d->server->waitForNewConnection(0);
        }
        if (proc->over || proc->job != id) {
            break;
        }
        if (proc->socket) {
            proc->socket->waitForReadyRead(20);
            d->read(*proc);
        }
        else if (proc->process) {
            proc->process->waitForFinished(20);
        }
        if (proc->process && proc->process->state() == QProcess::NotRunning) {
            d->finished(*proc);
            break;
        }
        if (now() - began > most && !proc->over && proc->job == id) {
            FC_WARN(d->doc.getName() << ": a worker took " << static_cast<int>(now() - began)
                                     << " s over a job (" << kind << "), let go");
            auto entry = d->jobs.find(id);
            if (entry != d->jobs.end()) {
                d->jobs.erase(entry);  // the client does it, no one is told
            }
            ++d->failed;
            d->kill(*proc);
            return Claim::Failed;
        }
    }
    it = d->jobs.find(id);
    if (it == d->jobs.end()) {
        return Claim::Done;
    }
    // Its worker died and it is queued again: the client does it
    if (death && !it->second.diedAt.empty()) {
        death->id = id;
        death->kind = it->second.job.kind;
        death->tag = it->second.job.tag;
        death->status = Result::Status::Failed;
        death->died = true;
        death->diedAt = it->second.diedAt;
        death->how = it->second.how;
        death->stack = it->second.stack;
        death->crashLog = it->second.crashLog;
    }
    d->jobs.erase(it);
    d->queue.erase(std::remove(d->queue.begin(), d->queue.end(), id), d->queue.end());
    return Claim::Failed;
}

void WorkerPool::spoiled(JobId job)
{
    if (!job) {
        return;
    }
    Private::Depth guard(*d, true);
    std::vector<Private::Proc*> list;
    for (auto& proc : d->procs) {
        list.push_back(proc.get());
    }
    for (auto proc : list) {
        // Still the one that made it, whatever it was told since: a move
        // along the log leaves what it made as it is
        if (proc->lastJob == job && proc->writing && !proc->job && !proc->over) {
            d->retire(*proc);
        }
    }
    // Work waiting is not left behind one that is going
    if (!d->copy.empty() && !d->queue.empty()) {
        d->grow();
    }
}

void WorkerPool::putIn(JobId job, long long fromSeq, long long toSeq,
                       const std::vector<std::string>& objects)
{
    if (!job || fromSeq <= 0 || toSeq < fromSeq || objects.empty()) {
        return;
    }
    for (auto& proc : d->procs) {
        // Only while what it holds is that job's: no job and no move since
        if (proc->lastJob == job && !proc->job && !proc->over && !proc->setUpSince) {
            proc->own = json {{"job", job}, {"from", fromSeq}, {"to", toSeq}, {"objects", objects}};
        }
    }
}

std::size_t WorkerPool::cancel(const std::function<bool(const std::string&)>& which)
{
    Private::Depth guard(*d, true);
    std::size_t count = 0;
    std::vector<JobId> running;
    for (auto it = d->jobs.begin(); it != d->jobs.end();) {
        if (it->second.dropped || !which(it->second.job.tag)) {
            ++it;
            continue;
        }
        ++count;
        if (it->second.running) {
            it->second.dropped = true;
            it->second.job.done = nullptr;
            running.push_back(it->first);
            ++it;
        }
        else {
            const JobId id = it->first;
            it = d->jobs.erase(it);
            d->queue.erase(std::remove(d->queue.begin(), d->queue.end(), id), d->queue.end());
        }
    }
    d->endDropped(running);
    if (count) {
        d->changedNotice();
    }
    return count;
}

void WorkerPool::stop(const std::string& why, bool unfit)
{
    Private::Depth guard(*d, true);
    if (!why.empty() && (started() || !d->procs.empty())) {
        d->reason = why;
    }
    auto list = std::move(d->procs);
    d->procs.clear();
    for (auto& proc : list) {
        proc->over = true;
        if (proc->socket) {
            QObject::disconnect(proc->socket.get(), nullptr, &d->context, nullptr);
        }
        if (proc->process) {
            QObject::disconnect(proc->process.get(), nullptr, &d->context, nullptr);
            if (proc->process->state() != QProcess::NotRunning) {
                proc->process->kill();
                proc->process->waitForFinished(2000);
            }
            if (proc->process->state() == QProcess::NotRunning) {
                removeLeftovers(proc->pid);
            }
        }
        d->gone.push_back(std::move(proc));
    }
    for (auto& s : d->strangers) {
        QObject::disconnect(s->socket.get(), nullptr, &d->context, nullptr);
        s->socket->abort();
        d->strangersGone.push_back(std::move(s));
    }
    d->strangers.clear();
    d->idleTimer.stop();
    d->stallTimer.stop();
    d->failedInRow = 0;
    auto jobs = std::move(d->jobs);
    d->jobs.clear();
    d->queue.clear();
    d->dropCopy();
    for (auto& [id, entry] : jobs) {
        if (entry.dropped || !entry.job.done) {
            continue;
        }
        Result result;
        result.id = id;
        result.kind = entry.job.kind;
        result.tag = entry.job.tag;
        result.status = unfit ? Result::Status::Unfit : Result::Status::Cancelled;
        result.error = d->reason;
        try {
            entry.job.done(result);
        }
        catch (Base::Exception& e) {
            e.ReportException();
        }
    }
    d->changedNotice();
}

std::size_t WorkerPool::releaseDirectory(const std::string& dir)
{
    Private::Depth guard(*d, true);
    if (dir.empty()) {
        return 0;
    }
    auto under = [&dir](const std::string& path) {
        return path.size() > dir.size() && path.compare(0, dir.size(), dir) == 0
            && (path[dir.size()] == '/' || path[dir.size()] == '\\');
    };
    // The next job's copy is read from where the store goes, and a worker
    // set up on it opens it whole: the old path is no more
    if (under(d->store)) {
        d->stale = true;
        ++d->staleMarks;
    }
    if (d->pending && under(d->pending->readFrom)) {
        d->abandonPending("its store moves");
    }
    std::size_t ended = 0;
    std::size_t left = 0;
    // Over a copy of the list: kill() takes the worker out of `procs`
    std::vector<Private::Proc*> list;
    for (auto& proc : d->procs) {
        list.push_back(proc.get());
    }
    for (auto proc : list) {
        if (proc->over || !under(proc->store)) {
            continue;
        }
        if (!proc->job) {
            // Nothing to make: ended now, not told to quit and waited for. A
            // worker that quits first joins its sandbox guest's boot (sec 66),
            // and the save waited for the rest of it -- 5 s, the whole wait,
            // on an Intel Mac whose cold boot is 5.7 s (sec 90). Its store
            // is open for reading only, and its leftovers go with it
            // (finished()). Quitting: an end the pool chose, no failure. No
            // job can come to it meanwhile: jobs are given on this thread
            proc->quitting = true;
            d->kill(*proc);
            ++ended;
            continue;
        }
        if (!proc->quitting) {
            proc->quitting = true;
            d->awaited(*proc);
            if (!proc->socket || !send(*proc->socket, json {{"type", "quit"}})) {
                d->kill(*proc);
                continue;
            }
            if (proc->over) {
                continue;  // ended inside the send
            }
        }
        // Read after its job, whose result comes as ever: not waited for
        // here, inside the document's change
        ++left;
    }
    if (ended || left) {
        FC_LOG(d->doc.getName() << ": " << ended << " worker(s) ended for the move of " << dir
                                << (left ? ", some still making a job" : ""));
        d->changedNotice();
    }
    return left;
}

void WorkerPool::designChanged(const DocumentObject* obj)
{
    Private::Depth guard(*d, true);
    if (d->copy.empty()) {
        return;
    }
    d->dropReached(obj, "the design changed");
}

void WorkerPool::poll(int ms)
{
    Private::Depth guard(*d, true);
    QElapsedTimer timer;
    timer.start();
    do {
        if (d->server && noEventLoop()) {
            d->server->waitForNewConnection(0);
            d->accept();
        }
        else if (ms > 0 && d->server) {
            // With an event loop a connection is taken by the server's own
            // notifier, which runs only in the loop: a wait -- waitWorkers()
            // from a script in the GUI -- lets it. Not a poll of none
            // (claim()'s, inside an evaluation), and no input: a click
            // handled in here would act inside the caller
            QCoreApplication::processEvents(QEventLoop::ExcludeUserInputEvents);
        }
        std::vector<Private::Stranger*> strangers;
        for (auto& s : d->strangers) {
            strangers.push_back(s.get());
        }
        for (auto s : strangers) {
            // The wait reads it itself, through readyRead, when it can
            if (s->socket && (s->socket->waitForReadyRead(0) || s->socket->bytesAvailable() > 0)) {
                d->readStranger(*s);
            }
        }
        std::vector<Private::Proc*> list;
        for (auto& proc : d->procs) {
            list.push_back(proc.get());
        }
        const int slice = ms > 0 && !list.empty()
            ? std::max(1, std::min(20, ms / static_cast<int>(list.size())))
            : 0;
        for (auto proc : list) {
            if (proc->over) {
                continue;
            }
            d->read(*proc);
            if (proc->over) {
                continue;
            }
            if (proc->quitting && proc->process) {
                // Told to go: what is left is its end
                if (proc->process->waitForFinished(slice) && !proc->over) {
                    d->finished(*proc);
                }
                continue;
            }
            if (proc->socket) {
                if (proc->socket->waitForReadyRead(slice)) {
                    d->read(*proc);
                }
                else if (proc->socket->state() != QLocalSocket::ConnectedState
                         && !proc->quitting) {
                    d->kill(*proc);
                    continue;
                }
            }
            // Without an event loop a process's end is seen only when asked
            if (proc->process && !proc->over && proc->process->waitForFinished(0)) {
                d->finished(*proc);
            }
            else if (proc->process && !proc->over
                     && proc->process->state() == QProcess::NotRunning) {
                d->finished(*proc);
            }
        }
        if (list.empty() && ms > 0 && d->server && d->strangers.empty() && noEventLoop()) {
            d->server->waitForNewConnection(std::min(ms, 20));
        }
        else if (list.empty() && ms > 0) {
            QThread::msleep(5);
        }
        d->checkIdle();
        d->checkStalled();
        if (noEventLoop()) {
            Private::checkMemoryDue();  // its timer runs only in a loop
        }
    } while (ms > 0 && timer.elapsed() < ms);
}

bool WorkerPool::wait(double seconds)
{
    Private::Depth guard(*d, true);
    QElapsedTimer timer;
    timer.start();
    for (;;) {
        bool pending = false;
        for (auto& [id, entry] : d->jobs) {
            if (!entry.dropped) {
                pending = true;
                break;
            }
        }
        if (!pending) {
            return true;
        }
        if (seconds >= 0 && timer.elapsed() >= static_cast<qint64>(seconds * 1000)) {
            return false;
        }
        poll(seconds == 0 ? 0 : 50);
    }
}

WorkerPool::Info WorkerPool::info() const
{
    Info info;
    info.workers = static_cast<int>(d->procs.size());
    info.limit = started() ? d->limit : workerLimit();
    info.spawned = d->spawned;
    info.adopted = d->adopted;
    info.keptOpenTimes = d->keptOpen;
    info.letGo = d->letGo;
    info.stalled = d->stalled;
    info.spoiled = d->spoiledCount;
    for (auto& proc : d->procs) {
        if (proc->job) {
            ++info.busy;
        }
        if (proc->keptOpen && !proc->quitting && !proc->over) {
            ++info.keptOpen;
        }
        info.pids.push_back(proc->pid);
    }
    info.queued = d->queue.size();
    info.resident = d->resident;
    info.done = d->done;
    info.failed = d->failed;
    info.reason = d->reason;
    info.available = !d->unavailable;
    info.directory = d->root;
    info.copy = d->dir;
    info.version = d->version;
    info.stale = d->stale;
    info.moves = d->moves;
    info.idleCopies = d->idleCopies;
    info.copyPhases = d->copyPhases;
    info.backgroundCopies = d->backgroundCopies;
    info.abandonedCopies = d->abandonedCopies;
    info.copyPending = d->pending != nullptr;
    info.reopens = d->reopens;
    info.ended = d->ended;
    info.kept = d->kept;
    info.startSeconds = d->startSeconds();
    info.endAfter = d->endAfter();
    info.leases = d->leases;
    info.leasesAsked = d->leasesAsked;
    info.readStore = !d->store.empty();
    info.blobs = d->blobs;
    return info;
}

std::vector<WorkerPool::Progress> WorkerPool::progress() const
{
    std::vector<Progress> list;
    const double t = now();
    for (auto& proc : d->procs) {
        if (proc->over || proc->quitting) {
            continue;
        }
        Progress p;
        p.worker = proc->number;
        if (!proc->socket) {
            p.stage = Progress::Stage::Starting;
            p.seconds = t - proc->spawnedAt;
        }
        else if (!proc->ready) {
            p.stage = Progress::Stage::Opening;
            p.seconds = proc->openingSince > 0 ? t - proc->openingSince : 0;
            p.done = proc->openDone;
            p.of = proc->openOf;
        }
        else if (proc->job) {
            p.stage = Progress::Stage::Making;
            p.job = proc->job;
            p.seconds = t - proc->began;
            auto it = d->jobs.find(proc->job);
            if (it != d->jobs.end()) {
                p.tag = it->second.job.tag;
                p.at = it->second.at;
                p.done = it->second.done;
                p.of = it->second.of;
            }
        }
        else {
            p.stage = Progress::Stage::Idle;
            p.seconds = proc->idleSince > 0 ? t - proc->idleSince : 0;
        }
        list.push_back(std::move(p));
    }
    for (JobId id : d->queue) {
        auto it = d->jobs.find(id);
        if (it == d->jobs.end() || it->second.running) {
            continue;
        }
        Progress p;
        p.stage = Progress::Stage::Queued;
        p.job = id;
        p.tag = it->second.job.tag;
        p.seconds = t - it->second.submittedAt;
        list.push_back(std::move(p));
    }
    return list;
}

void WorkerPool::stopStandby()
{
    Standby::stopAny();
}

WorkerPool::MemoryInfo WorkerPool::memory()
{
    MemoryInfo info;
    info.use = memoryUse();
    info.pressure = Base::memoryPressure();
    info.keepOpen = keepOpenAllowed(&info.why);
    return info;
}

WorkerPool::StandbyInfo WorkerPool::standby()
{
    StandbyInfo info;
    Standby& one = Standby::instance();
    one.look();
    info.pid = one.standing();
    info.connected = one.connected();
    info.started = one.started;
    info.handedOver = one.handedOver;
    info.retired = one.retired;
    return info;
}

const std::string& WorkerPool::reason() const
{
    return d->reason;
}

Document& WorkerPool::document() const
{
    return d->doc;
}

// --------------------------------------------------------------------------
// The worker's side

bool WorkerPool::registerKind(const std::string& kind, Handler handler)
{
    kinds()[kind] = std::move(handler);
    return true;
}

namespace
{

/// A Python kind, through freecad.worker._run, which says what came of it
/// as the reply's JSON
WorkerPool::Reply runPython(const WorkerPool::Request& request, const std::string& module)
{
    WorkerPool::Reply reply;
    Base::PyGILStateLocker lock;
    try {
        Py::Module worker(PyImport_ImportModule("freecad.worker"), true);
        Py::Callable run(worker.getAttr("_run"));
        Py::Tuple args(5);
        args.setItem(0, Py::String(request.kind));
        args.setItem(1, Py::String(request.document ? request.document->getName() : ""));
        args.setItem(2, Py::String(request.inputs));
        args.setItem(3, Py::String(request.out));
        args.setItem(4, Py::String(module));
        Py::Object said = run.apply(args);
        json answer = json::parse(Py::String(said).as_std_string("utf-8"), nullptr, false);
        if (!answer.is_object()) {
            reply.ok = false;
            reply.error = "freecad.worker answered what is not JSON";
            return reply;
        }
        reply.ok = answer.value("ok", false);
        reply.unfit = answer.value("unfit", false);
        reply.error = answer.value("error", std::string());
        auto output = answer.find("output");
        if (output != answer.end()) {
            reply.output = output->dump();
        }
    }
    catch (Py::Exception&) {
        Base::PyException e;
        reply.ok = false;
        reply.error = e.what();
    }
    return reply;
}

/** Each object of the copy given a view object to stand in for its view
 * provider, where freecad.worker_gui stands in for FreeCADGui: an execute()
 * that writes or reads its view -- OpticsWorkbench's Ray.execute writes
 * fp.ViewObject.LineColor -- does not fail on None, and what it touched
 * says the object is made by the asking process (docs/WorkerProcess.md
 * sec 72). ViewObject is never saved, and does not touch its object
 */
void attachViewStandIns(Document& doc, const std::string& views, const std::string& viewFile)
{
    Base::PyGILStateLocker lock;
    try {
        Py::Dict modules(PyImport_GetModuleDict());
        if (!modules.hasKey("freecad.worker_gui")) {
            return;
        }
        Py::Object module(modules.getItem("freecad.worker_gui"));
        if (!module.hasAttr("view_object")) {
            return;
        }
        // What the copy's view providers saved (sec 73): read as asked for
        {
            Py::Callable load(module.getAttr("load_views"));
            Py::Tuple args(3);
            args.setItem(0, Py::String(doc.getName()));
            args.setItem(1, Py::Bytes(views.data(), static_cast<int>(views.size())));
            args.setItem(2, Py::String(viewFile));
            load.apply(args);
        }
        Py::Callable make(module.getAttr("view_object"));
        for (auto obj : doc.getObjects()) {
            // Again at each setup: a move along the log reads the version's
            // saved views anew, and the stand-in reads what they say
            const char* type = obj->getViewProviderNameStored();
            if (!type || !type[0]) {
                type = obj->getViewProviderNameOverride();
            }
            Py::Tuple args(2);
            args.setItem(0, Py::asObject(obj->getPyObject()));
            args.setItem(1, Py::String(type ? type : ""));
            obj->ViewObject.setValue(make.apply(args));
        }
    }
    catch (Py::Exception&) {
        Base::PyException e;
        e.ReportException();
    }
}

std::string unfitFor(Document& doc, const json& proxies)
{
    if (!proxies.is_array()) {
        return {};
    }
    Base::PyGILStateLocker lock;
    for (auto& item : proxies) {
        if (!item.is_string()) {
            continue;
        }
        const std::string name = item.get<std::string>();
        auto obj = doc.getObject(name.c_str());
        auto proxy = obj ? freecad_cast<PropertyPythonObject*>(obj->getPropertyByName("Proxy"))
                         : nullptr;
        if (!proxy || proxy->getValue().isNone()) {
            return (obj ? std::string(obj->Label.getValue()) : name)
                + " has no Python class here";
        }
    }
    return {};
}

/** A worker's own progress, told to its pool for the progress bar there
 * (docs/WorkerProcess.md sec 104): the sequencer this process reports to,
 * put on top for as long as it serves. What this thread's outermost
 * sequence counts -- the copy's restore and reading its files, the job's
 * recompute -- goes to the pool as `progress {job, done, of}`, job 0 for the
 * open: when the top sequence steps, at most once every 200 ms and only when
 * it changed, from this thread only (another thread's sequence that came to
 * the top is not said: the socket is this thread's), and only while a setup
 * or a job is being made. Otherwise it is the console sequencer a worker
 * had before: what that prints and does, it does.
 */
class ProgressRelay: public Base::ConsoleSequencer
{
public:
    explicit ProgressRelay(QLocalSocket& socket)
        : socket(socket)
    {}
    /// What is being made now: the setup (0) or a job; -1 for nothing
    void track(WorkerPool::JobId id)
    {
        job = id;
        last = 0;
        lastDone = -1;
        lastOf = -1;
    }
    /// track() for as long as it lives
    struct Tracking
    {
        Tracking(ProgressRelay& relay, WorkerPool::JobId id)
            : relay(relay)
        {
            relay.track(id);
        }
        ~Tracking()
        {
            relay.track(-1);
        }
        Tracking(const Tracking&) = delete;
        Tracking& operator=(const Tracking&) = delete;
        ProgressRelay& relay;
    };

protected:
    void startStep(bool blocking) override
    {
        ConsoleSequencer::startStep(blocking);
        say();
    }
    void nextStep(bool canAbort) override
    {
        ConsoleSequencer::nextStep(canAbort);
        say();
    }

private:
    /** What is said is this thread's outermost sequence -- the open's, the
     * job's recompute -- not the one at the top: a shape read in the open
     * starts an indicator of its own (Part's ProgressIndicator, 100 steps)
     * that takes the top beside a sequence that keeps the input, and said
     * as it is, each began at 0 of 100. Its steps are what call here; the
     * count said is the outer one's, as the manager has it
     */
    void say()
    {
        if (job < 0 || QThread::currentThread() != socket.thread()
            || socket.state() != QLocalSocket::ConnectedState) {
            return;
        }
        const double t = now();
        // A sequence's last step is looked at whatever the time: an open
        // over in less than the limit is not left showing 0 of its count
        if (t - last < 0.2 && nProgress < nTotalSteps) {
            return;
        }
        auto snap = Base::SequencerManager::snapshot(1);
        const Base::SequencerManager::Info* outer = nullptr;
        for (auto& info : snap.sequences) {
            if (info.depth == 0 && info.mainThread && info.total > 0) {
                outer = &info;
                break;
            }
        }
        // Only the document's own sequences are a count of what the user
        // waits on: the restore, reading its files, loading its shapes, the
        // recompute. Another left the outermost -- a shape read's OCCT
        // indicator, 100 steps, named by its scope -- sat at 0 of 100 for
        // the last 8 s of the reporter's open. Said as nothing counted: the
        // bar busy with its seconds
        static const char* const counted[] = {"Restoring document",
                                              "Importing project files",
                                              "Loading shapes",
                                              "Recompute"};
        bool known = false;
        for (auto name : counted) {
            known = known || (outer && outer->text.rfind(name, 0) == 0);
        }
        long done = 0;
        long of = 0;
        if (known) {
            done = static_cast<long>(std::min(outer->progress, outer->total));
            of = static_cast<long>(outer->total);
        }
        if (done == lastDone && of == lastOf) {
            return;
        }
        last = t;
        lastDone = done;
        lastOf = of;
        send(socket, json {{"type", "progress"}, {"job", job}, {"done", done}, {"of", of}});
    }

    QLocalSocket& socket;
    WorkerPool::JobId job = -1;
    double last = 0;
    long lastDone = -1;
    long lastOf = -1;
};

}  // namespace

bool WorkerPool::serving()
{
    static const bool worker = !qEnvironmentVariableIsEmpty(ServerVariable);
    return worker;
}

/** The socket's end is read between two jobs only: a worker making a long one
 * went on with it for nobody, minutes or hours, after a program that crashed or
 * was ended (register 1182), and a helper with a long mesh and its gigabytes
 * (1203). Another process is the parent then.
 */
void WorkerPool::endWithTheParent()
{
#if defined(FC_OS_LINUX) || defined(FC_OS_MACOSX)
    std::thread([parent = getppid()] {
        while (getppid() == parent) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
        }
        _exit(3);
    }).detach();
#endif
}

int WorkerPool::serve()
{
    endWithTheParent();
    Application::ensureCoreApplication();
    // A crash says where it was, what was on the stack, to the pool (sec 35)
    WorkerCrash::install();
    const QByteArray name = qgetenv(ServerVariable);
    const QByteArray token = qgetenv(TokenVariable);
    if (name.isEmpty()) {
        Base::Console().error("No pool to serve: %s is not set\n", ServerVariable);
        return 2;
    }
    QLocalSocket socket;
    socket.connectToServer(QString::fromLocal8Bit(name));
    if (!socket.waitForConnected(10000)) {
        Base::Console().error("Cannot reach the pool: %s\n",
                              socket.errorString().toStdString().c_str());
        return 2;
    }
    // Workers/DelayHelloSeconds, a test's: this process's hello said that
    // much later, so that its pool sees it starting for that long -- the
    // progress bar's "starting a worker", busy with nothing counted
    // (docs/WorkerProcess.md sec 104), made long enough to be seen on a
    // fast box. As DelayFirstReadySeconds: read from this worker's own
    // copied user.cfg; not a number or not above 0, none; at most 30 s
    {
        const double delay =
            App::WorkerParams::getDelayHelloSeconds();
        if (std::isfinite(delay) && delay > 0.0) {
            std::this_thread::sleep_for(std::chrono::duration<double>(std::min(delay, 30.0)));
        }
    }
    send(socket, json {{"type", "hello"},
                       {"token", token.toStdString()},
                       {"pid", static_cast<long>(QCoreApplication::applicationPid())}});
    // This process's sequences said to the pool as it opens and makes (sec 104)
    ProgressRelay progress(socket);
    // Workers/DelayFirstReadySeconds (below): only this process's first
    bool firstReady = true;
    // The sandbox's guest booted beside the copy's open rather than by the
    // first expression of the first job, which waited 1.7 s for it on the
    // mini (docs/WorkerProcess.md sec 66, 67): nothing where expressions are
    // not routed. The host's lock lets an evaluation meanwhile wait for the
    // boot without holding Python's (ExpressionImageHost.cpp, HostLock)
    struct Boot
    {
        std::thread thread;
        ~Boot()
        {
            if (thread.joinable()) {
                if (Py_IsInitialized() && PyGILState_Check()) {
                    Base::PyGILStateRelease unlock;
                    thread.join();
                }
                else {
                    thread.join();
                }
            }
        }
    } boot;
    if (App::WorkerParams::getBootSandbox()) {
#ifdef FC_EXPR_IMAGE_HOST
        // Made here, on this thread: their first use reads the sandbox's
        // parameters (SandboxParams' copy, the host's budget), and the
        // parameters are Xerces' DOM, not safe from two threads. Booted on
        // the thread below, they read none (ParameterWorkerScope)
        (void)SandboxParams::getEvaluate();
        (void)ExpressionSandbox::ImageHost::instance();
#endif
        // The sandbox's string preferences too, read here and put in force
        // on the boot thread: copying one there while this thread assigns
        // it on a change is a race on the std::string (SandboxSettings.h)
        boot.thread = std::thread([settings = SandboxSettings::read()] {
            ParameterWorkerScope scope("WorkerPoolBoot");
            SandboxSettingsScope sandbox(settings);
            try {
                ExpressionSandbox::evaluationRouted();
            }
            catch (...) {
            }
        });
    }
    // What it says through the Console goes to the pool too (sec 27), until
    // the socket goes: retired before it, last in first out
    auto relay = new Relay(socket);
    Base::Console().AttachObserver(relay);
    struct Retire
    {
        Relay* relay;
        ~Retire()
        {
            Base::Console().RetireObserver(relay);
        }
    } retire {relay};
    std::string buffer;
    Document* doc = nullptr;
    // The pool's process's store, read for the version and to move along
    // its log (docs/WorkerProcess.md sec 3, 4)
    std::shared_ptr<FileHistory> reader;
    std::string readerStore;
    int64_t held = 0;  ///< the version `doc` is, read from `reader`; 0 for none
    std::string folder;  ///< the folder `doc` was read from, its files with it
    // The last job made, and whether it was set up since: a move right after
    // it may keep the values that job made as they are held (sec 29)
    JobId lastJob = 0;
    bool setUpSince = true;
    // What changed the copy, counted: Request::copyEvent
    std::uint64_t copyEvents = 0;
    auto closeDoc = [&]() {
        if (doc) {
            GetApplication().closeDocument(doc->getName());
        }
        doc = nullptr;
        held = 0;
        // Gone with the document, unless kept, as the pool keeps its own,
        // for a look
        if (!folder.empty() && !App::WorkerParams::getKeepJob()) {
            removeTree(folder);
        }
        folder.clear();
    };
    // A message from the pool: one set aside first, then the socket's. 0
    // for one, -1 when it is not a message, -2 when the pool has gone
    std::deque<std::pair<json, std::string>> pending;
    auto receive = [&](json& header, std::string& body, bool keep) {
        if (keep && !pending.empty()) {
            header = std::move(pending.front().first);
            body = std::move(pending.front().second);
            pending.pop_front();
            return 0;
        }
        int got = 0;
        while ((got = take(buffer, header, body)) == 0) {
            if (socket.bytesAvailable() == 0) {
                if (socket.state() != QLocalSocket::ConnectedState) {
                    return -2;
                }
                bool ready = false;
                // Python's lock let go while nothing comes: the guest's
                // boot on its own thread takes it for what it asks of the
                // host
                if (Py_IsInitialized() && PyGILState_Check()) {
                    Base::PyGILStateRelease unlock;
                    ready = socket.waitForReadyRead(1000);
                }
                else {
                    ready = socket.waitForReadyRead(1000);
                }
                if (!ready) {
                    continue;
                }
            }
            QByteArray bytes = socket.readAll();
            buffer.append(bytes.constData(), static_cast<std::size_t>(bytes.size()));
        }
        return got < 0 ? -1 : 0;
    };
    // New strings are given ids the pool's table leased this worker (sec
    // 15): a result's strings go back under them, and what is read in later
    // from the store, under that table's ids, never meets one given here.
    // Shared by every table the copy uses, and kept when it is reopened
    std::shared_ptr<StringIDLease> lease;
    // The expression permissions the pool's process decides by, which this
    // one decides by alone from the first setup on (sec 23): a state that
    // cannot be read leaves the job, or the copy, refused
    auto adoptSecurity = [](const json& header) {
        auto it = header.find("security");
        if (it == header.end() || !it->is_string()) {
            return;
        }
        std::string why;
        if (!ExpressionSecurity::Runtime::instance().adoptState(it->get<std::string>(), &why)) {
            THROWM(Base::RuntimeError, "cannot take the expression permissions: " + why);
        }
    };
    auto useLease = [&lease](const StringHasherRef& hasher) {
        if (hasher && lease) {
            hasher->setLease(lease);
        }
    };
    auto startLease = [&](const json& range) {
        if (lease || !range.is_object()) {
            return;
        }
        const long first = range.value("first", 0L);
        const long count = range.value("count", 0L);
        if (first <= 0 || count <= 0) {
            return;
        }
        lease = std::make_shared<StringIDLease>();
        lease->add(first, count);
        // Run out in a job: asked for, and waited for, what else the pool
        // says meanwhile kept for after it
        lease->more = [&](long& next, long& n) {
            if (!send(socket, json {{"type", "ids"}, {"stale", lease->stale}})) {
                return false;
            }
            for (;;) {
                json header;
                std::string body;
                if (receive(header, body, false) < 0) {
                    return false;
                }
                if (header.value("type", "") == "ids") {
                    next = header.value("first", 0L);
                    n = header.value("count", 0L);
                    return next > 0 && n > 0;
                }
                pending.emplace_back(std::move(header), std::move(body));
            }
        };
    };
    // Move `doc`, version `from` at row `fromSeq`, to the state at row
    // `toSeq` through the rows between: only what they changed is restored,
    // nothing recomputed (sec 4). False, nothing done, when they cannot be
    // folded: a value the store no longer has, a row trimmed
    auto moveAlong = [&](int64_t from, int64_t fromSeq, int64_t toSeq) {
        TransactionLogCore& core = *reader->logCore();
        core.refreshReader();
        LogVersion at;
        at.num = from;
        at.seq = fromSeq;
        TransactionLog through(*doc, &at);
        return doc->moveAlongLogQuietly(fromSeq, toSeq, &through);
    };
    for (;;) {
        json header;
        std::string body;
        const int got = receive(header, body, true);
        if (got < 0) {
            break;  // the pool has gone, or said what is not a message
        }
        const std::string type = header.value("type", "");
        if (type == "quit") {
            break;
        }
        if (type == "setup") {
            // The open's own count said while it runs: the copy's restore
            // (sec 104)
            ProgressRelay::Tracking tracking(progress, 0);
            std::string why;
            const bool later = doc != nullptr;
            bool moved = false;
            const double began = now();
            long kept = 0;
            relay->bLog = header.value("relayLog", false);
            if (auto settings = header.find("settings");
                settings != header.end() && settings->is_object()) {
                // Taken standing by a pool (sec 69): started with the
                // settings as they were then, brought to the pool's
                auto bring = [](ParameterManager& mine, const std::string& path) {
                    if (path.empty()) {
                        return;
                    }
                    auto theirs = ParameterManager::Create();
                    if (theirs->LoadDocument(path.c_str()) != 1) {
                        FC_WARN("cannot read the pool's settings " << path);
                        return;
                    }
                    syncParameters(mine, *theirs);
                };
                try {
                    bring(GetApplication().GetUserParameter(),
                          settings->value("user", std::string()));
                    bring(GetApplication().GetSystemParameter(),
                          settings->value("system", std::string()));
                }
                catch (Base::Exception& e) {
                    FC_WARN("taking the pool's settings: " << e.what());
                }
            }
            // Each Python object the copy's restore cannot make here. Its
            // object would be recomputed with no code of its own: the
            // copy is answered unfit, whatever the pool's list of objects
            // with a class says (docs/WorkerProcess.md sec 72). The list
            // is the pool's view of its own document; this is the copy's
            // ...unless the pool could not make it either ("unmadeHere"):
            // there and here it is made by its base class, the same result
            // (sec 93, report 294). Only a class that fails HERE alone --
            // an addon whose import needs the GUI -- makes the copy unfit
            takeRefusals(header);
            std::set<std::string> unmadeThere;
            for (const auto& n : header.value("unmadeHere", json::array())) {
                if (n.is_string()) {
                    unmadeThere.insert(n.get<std::string>());
                }
            }
            std::string unmade;
            PropertyPythonObject::setRestoreFailed(
                [&unmade, &unmadeThere](const PropertyPythonObject& prop, const std::string& cls,
                                        const std::string& error) {
                    if (!unmade.empty()) {
                        return;
                    }
                    auto owner = freecad_cast<DocumentObject*>(prop.getContainer());
                    if (owner && owner->getNameInDocument()
                        && unmadeThere.count(owner->getNameInDocument())) {
                        return;
                    }
                    unmade = (owner ? std::string(owner->getFullName()) : std::string("an object"))
                        + (cls.empty() ? std::string() : " (" + cls + ")")
                        + " cannot be restored in a worker: " + error;
                });
            struct Unobserve
            {
                ~Unobserve()
                {
                    PropertyPythonObject::setRestoreFailed({});
                }
            } unobserve;
            // Where the copy was read from, for its saved views (sec 73)
            std::string fromStore;
            std::string fromFile;
            try {
                adoptSecurity(header);
                const std::string file = header.value("document", std::string());
                const std::string store = header.value("store", std::string());
                const int64_t num = header.value("version", int64_t(0));
                fromStore = store;
                fromFile = file;
                if (auto ids = header.find("ids"); ids != header.end()) {
                    startLease(*ids);
                }
                const int64_t from = header.value("from", int64_t(0));
                const int64_t fromSeq = header.value("fromSeq", int64_t(0));
                const int64_t toSeq = header.value("toSeq", int64_t(0));
                if (doc && reader && held > 0 && held == from && fromSeq > 0 && toSeq > 0
                    && store == readerStore) {
                    try {
                        // Across the rows its last result was put in as:
                        // what it sent is kept as it holds it, not read back
                        // as the other process wrote it again (sec 29)
                        std::unique_ptr<LogMoveKeep> keep;
                        auto own = header.find("own");
                        if (own != header.end() && own->is_object() && !setUpSince
                            && own->value("job", JobId(0)) == lastJob) {
                            const int64_t first = own->value("from", int64_t(0));
                            const int64_t last = own->value("to", int64_t(0));
                            std::set<std::string> names;
                            for (auto& n : own->value("objects", json::array())) {
                                if (n.is_string()) {
                                    names.insert(n.get<std::string>());
                                }
                            }
                            Document* d = doc;
                            keep = std::make_unique<LogMoveKeep>(
                                *doc, [d, first, last, names](long cid, const std::string& prop,
                                                             int64_t txn) {
                                    if (txn < first || txn > last) {
                                        return false;
                                    }
                                    auto obj = d->getObjectByID(cid);
                                    const char* name = obj ? obj->getNameInDocument() : nullptr;
                                    return name && names.count(name) > 0
                                        && WorkerRecompute::sent(name, prop);
                                });
                        }
                        moved = moveAlong(from, fromSeq, toSeq);
                        if (keep) {
                            kept = keep->kept;
                        }
                    }
                    catch (Base::Exception& e) {
                        FC_WARN("moving along the log: " << e.what());
                        moved = false;
                    }
                    if (moved) {
                        held = num;
                    }
                    else {
                        FC_LOG("the rows from version " << from << " to " << num
                                                        << " not folded: opened whole");
                    }
                }
                // Opened, or moved along rows: the copy changed. Moved over
                // none, it did not
                if (!moved || toSeq != fromSeq) {
                    ++copyEvents;
                }
                if (!moved) {
                    closeDoc();
                    // What the open changes of the values read is kept as read
                    struct Opening
                    {
                        Opening() { WorkerRecompute::openingCopy(true); }
                        ~Opening() { WorkerRecompute::openingCopy(false); }
                    } opening;
                    if (!store.empty()) {
                        // The version read from the pool's process's store
                        // (sec 3), written out here as the unpacked project a
                        // restore reads, and opened as a version of that file:
                        // its strings, its blobs, the reader's, which a move
                        // goes on reading. The blobs are found there by hash,
                        // not written
                        if (!reader || readerStore != store) {
                            std::string failed;
                            reader = FileHistory::openReader(
                                store, header.value("blobs", std::string()), &failed);
                            if (!reader) {
                                THROWM(Base::RuntimeError, failed);
                            }
                            readerStore = store;
                        }
                        else {
                            reader->logCore()->refreshReader();
                        }
                        useLease(reader->hasher());
                        TransactionLogCore& core = *reader->logCore();
                        folder = file;
                        Document::materialiseVersion(core, num, file, true);
                        auto& app = GetApplication();
                        // Named as the document it is a copy of, alone here
                        const std::string name = app.getUniqueDocumentName(
                            header.value("name", std::string("Copy")).c_str(), true);
                        doc = app.newDocument(name.c_str(), name.c_str(), false, false, false);
                        if (!doc) {
                            THROWM(Base::RuntimeError, "cannot make the copy's document");
                        }
                        // Nothing is undone here
                        doc->setUndoMode(0);
                        // A file of its own, in the copy's folder and not
                        // there: a link to another file says it by the way
                        // from its document's, and in one with none is left
                        // empty, its error with no name (register 1083)
                        doc->_restoreAsVersion(reader, file,
                                               file + "/" + doc->getName() + ".FCStd");
                        useLease(doc->getStringHasher());
                        held = num;
                    }
                    else {
                        doc = GetApplication().openDocument(file.c_str(), false);
                        if (doc) {
                            useLease(doc->getStringHasher());
                            doc->setUndoMode(0);
                        }
                    }
                }
                if (!doc) {
                    why = "cannot open " + file;
                }
                else if (doc->testStatus(Document::RestoreError)) {
                    // Nothing made of a part is the document's
                    why = "only a part of the copy could be read: " + doc->incompleteWhy();
                }
                else {
                    if (auto label = header.find("label");
                        label != header.end() && label->is_string()) {
                        doc->Label.setValue(label->get<std::string>());
                    }
                    // Names spelled as the pool's table spells them
                    if (auto indexed = header.find("indexed");
                        indexed != header.end() && indexed->is_boolean()) {
                        if (StringHasherRef hasher = doc->getStringHasher()) {
                            hasher->setIndexedNames(indexed->get<bool>());
                        }
                        if (reader && reader->hasher()) {
                            reader->hasher()->setIndexedNames(indexed->get<bool>());
                        }
                    }
                    if (header.value("contentids", false)) {
                        const auto registry =
                            StringHasher::registryFromText(header.value("registry", std::string()));
                        for (StringHasherRef hasher :
                             {doc->getStringHasher(),
                              reader ? reader->hasher() : StringHasherRef()}) {
                            if (hasher) {
                                hasher->takeRegistry(registry);
                                hasher->setContentIds(true);
                            }
                        }
                    }
                    // The restore's own word first: it names the class and
                    // what its import raised
                    why = !unmade.empty()
                        ? unmade
                        : unfitFor(*doc, header.value("proxies", json::array()));
                }
            }
            catch (Base::Exception& e) {
                why = std::string("cannot open the document: ") + e.what();
            }
            if (why.empty()) {
                // The views as the version saved them: the store's entry of
                // it, which a move along the log reads anew; or the copy's
                // own file -- the saved copy, or the folder it was read from
                std::string views;
                std::string viewFile;
                if (reader && !fromStore.empty() && held > 0) {
                    try {
                        TransactionLogCore& core = *reader->logCore();
                        for (const auto& e : core.store().manifest(held)) {
                            if (e.entry == "GuiDocument.xml") {
                                CapturedValue v;
                                if (core.readValue(e.hash, v)) {
                                    views = std::move(v.fragment);
                                }
                                break;
                            }
                        }
                    }
                    catch (Base::Exception& e) {
                        FC_LOG("the version's views not read: " << e.what());
                    }
                }
                if (views.empty()) {
                    viewFile = !fromStore.empty() && !folder.empty()
                        ? folder + "/GuiDocument.xml"
                        : fromFile;
                }
                attachViewStandIns(*doc, views, viewFile);
                // Workers/DelayFirstReadySeconds, a test's: this process's
                // first ready said that much later, a slow start on demand
                // (a split's late-start path, TestWorkerPool). Read from
                // this worker's own copied user.cfg, never the pool's
                // process; not a number or not above 0, none; at most 30 s,
                // so that a stray value cannot hang a pool's start. Every
                // worker process's first ready, a standby's too -- which a
                // standby sends as it is set up ahead of need, so a pool
                // that takes one standing meets no delay
                if (firstReady) {
                    firstReady = false;
                    const double delay =
                        App::WorkerParams::getDelayFirstReadySeconds();
                    if (std::isfinite(delay) && delay > 0.0) {
                        std::this_thread::sleep_for(
                            std::chrono::duration<double>(std::min(delay, 30.0)));
                    }
                }
                json ready {{"type", "ready"},
                            {"resident", residentBytes()},
                            {"seconds", now() - began}};
                if (later) {
                    ready["moved"] = moved;
                }
                if (kept) {
                    ready["kept"] = kept;
                }
                if (doc) {
                    const auto lacks = doc->getFileBlobManager().takeUnserved();
                    if (!lacks.empty()) {
                        ready["lacks"] = lacks;
                    }
                }
                relay->flush();
                send(socket, ready);
            }
            else {
                send(socket, json {{"type", "unfit"}, {"error", why}});
                break;
            }
            setUpSince = true;
            continue;
        }
        if (type != "job") {
            continue;
        }
        if (auto numbers = header.find("numbers");
            numbers != header.end() && numbers->is_object()) {
            Base::setNumberSigns({numbers->value("language", std::string()),
                                  numbers->value("decimal", std::string(".")),
                                  numbers->value("group", std::string())});
        }
        std::string refused;
        try {
            adoptSecurity(header);
        }
        catch (Base::Exception& e) {
            refused = e.what();
        }
        Request request;
        request.kind = header.value("kind", std::string());
        auto inputs = header.find("inputs");
        request.inputs = inputs != header.end() ? inputs->dump() : std::string("{}");
        request.out = header.value("out", std::string());
        request.document = doc;
        request.copyEvent = ++copyEvents;
        // Said as it changes, flushed as it is: a worker that dies next has
        // said it (sec 34)
        const JobId jobId = header.value("job", JobId(0));
        // The job's own count said while it runs (sec 104)
        ProgressRelay::Tracking tracking(progress, jobId);
        std::string lastAt;
        WorkerCrash::setAt(std::string());
        request.at = [&](const std::string& where) {
            if (where == lastAt) {
                return;
            }
            lastAt = where;
            WorkerCrash::setAt(where);
            send(socket, json {{"type", "at"}, {"job", jobId}, {"what", where}});
        };
        const double began = now();
        Reply reply;
        auto handler = kinds().find(request.kind);
        auto& security = ExpressionSecurity::Runtime::instance();
        const std::size_t refusals = security.refusals();
        try {
            if (!refused.empty()) {
                reply.unfit = true;
                reply.error = refused;
            }
            else if (handler != kinds().end()) {
                reply = handler->second(request);
            }
            else {
                reply = runPython(request, header.value("module", std::string()));
            }
        }
        catch (Base::Exception& e) {
            reply.ok = false;
            reply.error = e.what();
        }
        catch (std::exception& e) {
            reply.ok = false;
            reply.error = e.what();
        }
        WorkerCrash::setAt(std::string());
        // A permission refused here is asked for, and the work done, by the
        // pool's process: it records the refusal and puts the question to
        // the user, where an answer the worker gave would be an error put
        // in with nobody asked (docs/WorkerProcess.md sec 23)
        if (security.refusals() != refusals && !reply.unfit) {
            reply.unfit = true;
            reply.error = "an expression permission was refused";
        }
        json output = json::parse(reply.output, nullptr, false);
        if (output.is_discarded()) {
            output = json::object();
        }
        json answer {{"type", "result"},
                     {"job", header.value("job", JobId(0))},
                     {"ok", reply.ok && !reply.unfit},
                     {"unfit", reply.unfit},
                     {"error", reply.error},
                     {"output", output},
                     {"seconds", now() - began},
                     {"resident", residentBytes()}};
        relay->flush();  // what other threads said, before the result
        lastJob = header.value("job", JobId(0));
        setUpSince = false;
        // A result too big to go is answered as a failure saying so: not
        // sent, the worker would end and its job go to another (sec 80)
        std::string why;
        QByteArray bytes = message(answer, std::string(), &why);
        if (bytes.isEmpty()) {
            answer["ok"] = false;
            answer["unfit"] = false;
            answer["output"] = json::object();
            answer["error"] = "its result is " + why;
            bytes = message(answer);
        }
        if (!send(socket, bytes)) {
            break;
        }
    }
    closeDoc();
    if (lease) {
        lease->more = nullptr;  // what it reaches goes now
    }
    flush(socket, 30000);
    socket.disconnectFromServer();
    return 0;
}

// --------------------------------------------------------------------------
// Python: FreeCAD.workerPool(doc)

namespace
{

const char* levelName(Base::LogStyle level)
{
    switch (level) {
        case Base::LogStyle::Warning:
            return "Warning";
        case Base::LogStyle::Message:
            return "Message";
        case Base::LogStyle::Error:
            return "Error";
        case Base::LogStyle::Log:
            return "Log";
        case Base::LogStyle::Critical:
            return "Critical";
        case Base::LogStyle::Notification:
            return "Notification";
    }
    return "";
}

const char* statusName(WorkerPool::Result::Status status)
{
    switch (status) {
        case WorkerPool::Result::Status::Done:
            return "Done";
        case WorkerPool::Result::Status::Failed:
            return "Failed";
        case WorkerPool::Result::Status::Unfit:
            return "Unfit";
        case WorkerPool::Result::Status::Cancelled:
            return "Cancelled";
    }
    return "Failed";
}

Py::Object fromJson(const std::string& text)
{
    Py::Module mod(PyImport_ImportModule("json"), true);
    Py::Callable loads(mod.getAttr("loads"));
    Py::Tuple args(1);
    args.setItem(0, Py::String(text));
    return loads.apply(args);
}

std::string toJson(const Py::Object& obj)
{
    Py::Module mod(PyImport_ImportModule("json"), true);
    Py::Callable dumps(mod.getAttr("dumps"));
    Py::Tuple args(1);
    args.setItem(0, obj);
    return Py::String(dumps.apply(args)).as_std_string("utf-8");
}

class WorkerPoolPy: public Py::PythonExtension<WorkerPoolPy>
{
public:
    static void init_type()
    {
        behaviors().name("WorkerPool");
        behaviors().doc("The worker processes of a document (docs/WorkerProcess.md)");
        behaviors().supportRepr();
        behaviors().supportGetattr();
        add_varargs_method("start", &WorkerPoolPy::start,
                           "start() -> bool: take the document's copy and start a worker");
        add_keyword_method("submit", &WorkerPoolPy::submit,
                           "submit(kind, inputs={}, module='', tag='', reads=None, pinned=False) ->\n"
                           "job id, 0 if not started; reads: the objects (or names) its result is\n"
                           "made from; pinned: made on the copy standing now, whatever changes");
        add_varargs_method("claim", &WorkerPoolPy::claim,
                           "claim(id) -> 'Yours', 'Done', 'Failed' or 'Unknown'");
        add_varargs_method("state", &WorkerPoolPy::state,
                           "state(id) -> 'Queued', 'Running' or 'Unknown'");
        add_varargs_method("result", &WorkerPoolPy::result,
                           "result(id) -> dict or None: what came of a job, once");
        add_varargs_method("cancel", &WorkerPoolPy::cancel, "cancel(tag) -> count");
        add_varargs_method("stop", &WorkerPoolPy::stop, "stop(reason='stopped')");
        add_varargs_method("poll", &WorkerPoolPy::poll, "poll(ms=0)");
        add_varargs_method("wait", &WorkerPoolPy::wait,
                           "wait(seconds=-1) -> bool: no job queued or running");
        add_varargs_method("info", &WorkerPoolPy::info, "info() -> dict");
        add_varargs_method("standby", &WorkerPoolPy::standby,
                           "standby() -> dict: the worker standing for any pool to take");
        add_varargs_method("memory", &WorkerPoolPy::memory,
                           "memory() -> dict: the machine's memory as judged for keeping a "
                           "worker's copy open (Use, Pressure, KeepOpen, Why)");
        add_varargs_method("recompute", &WorkerPoolPy::recompute,
                           "recompute(objs=None, force=False) -> bool: hand the recompute of\n"
                           "objs, or of what is touched, and of what depends on them, to a\n"
                           "worker; its result is put in when it comes (docs/WorkerProcess.md\n"
                           "sec 19). A document that skips recomputes is handed over only\n"
                           "with force, as its recompute() makes it only when forced");
        add_varargs_method("recomputing", &WorkerPoolPy::recomputing,
                           "recomputing() -> bool: a recompute is with the workers, or has\n"
                           "come and is not put in yet");
        add_varargs_method("waitRecompute", &WorkerPoolPy::waitRecompute,
                           "waitRecompute(seconds=-1) -> bool: put in what comes until none\n"
                           "is running");
        add_varargs_method("cancelRecompute", &WorkerPoolPy::cancelRecompute,
                           "cancelRecompute(reason='cancelled')");
        add_varargs_method("recomputeInfo", &WorkerPoolPy::recomputeInfo,
                           "recomputeInfo() -> dict");
        add_varargs_method("recomputeProgress", &WorkerPoolPy::recomputeProgress,
                           "recomputeProgress() -> dict: where the one with the workers is, "
                           "as its progress bar reads it (docs/WorkerProcess.md sec 104)");
        add_varargs_method("expectedRecompute", &WorkerPoolPy::expectedRecompute,
                           "expectedRecompute([objects]) -> (seconds, unknown): what the "
                           "recompute of what is touched -- or of `objects` and what depends "
                           "on them -- would take here, by what its objects took when last "
                           "made; the first call starts noting it");
    }

    explicit WorkerPoolPy(const std::string& name)
        : name(name)
    {}

    Py::Object repr() override
    {
        return Py::String("<WorkerPool of " + name + ">");
    }

    WorkerPool& pool()
    {
        auto doc = GetApplication().getDocument(name.c_str());
        if (!doc) {
            throw Py::RuntimeError("the document is gone");
        }
        return *WorkerPool::of(*doc);
    }

    Py::Object start(const Py::Tuple&)
    {
        return Py::Boolean(pool().start());
    }

    Py::Object submit(const Py::Tuple& args, const Py::Dict& kwds)
    {
        static const std::array<const char*, 7> keywords {"kind", "inputs", "module", "tag",
                                                          "reads", "pinned", nullptr};
        const char* kind = nullptr;
        PyObject* inputs = nullptr;
        const char* module = "";
        const char* tag = "";
        PyObject* reads = nullptr;
        PyObject* pinned = Py_False;
        if (!Base::Wrapped_ParseTupleAndKeywords(args.ptr(), kwds.ptr(), "s|OssOO!", keywords,
                                                 &kind, &inputs, &module, &tag, &reads,
                                                 &PyBool_Type, &pinned)) {
            throw Py::Exception();
        }
        WorkerPool& p = pool();
        WorkerPool::Job job;
        job.kind = kind;
        job.inputs = inputs ? toJson(Py::Object(inputs)) : std::string("{}");
        job.module = module;
        job.tag = tag;
        job.pinned = PyObject_IsTrue(pinned) != 0;
        if (reads && reads != Py_None) {
            // Names, or the objects themselves
            Py::Sequence seq(reads);
            for (Py::Sequence::size_type i = 0; i < seq.size(); ++i) {
                Py::Object item(seq[i]);
                if (PyObject_TypeCheck(item.ptr(), &DocumentObjectPy::Type)) {
                    auto obj = static_cast<DocumentObjectPy*>(item.ptr())->getDocumentObjectPtr();
                    if (obj && obj->getNameInDocument()) {
                        job.reads.emplace_back(obj->getNameInDocument());
                    }
                }
                else {
                    job.reads.push_back(Py::String(item).as_std_string("utf-8"));
                }
            }
        }
        WorkerPool* raw = &p;
        job.done = [raw](WorkerPool::Result& r) {
            WorkerPool::Result kept = r;
            r.file.clear();  // kept for Python, gone with the pool's directory
            keptResults()[raw][r.id] = std::move(kept);
        };
        return Py::Long(p.submit(std::move(job)));
    }

    Py::Object claim(const Py::Tuple& args)
    {
        long id = 0;
        if (!PyArg_ParseTuple(args.ptr(), "l", &id)) {
            throw Py::Exception();
        }
        switch (pool().claim(id)) {
            case WorkerPool::Claim::Yours:
                return Py::String("Yours");
            case WorkerPool::Claim::Done:
                return Py::String("Done");
            case WorkerPool::Claim::Failed:
                return Py::String("Failed");
            default:
                return Py::String("Unknown");
        }
    }

    Py::Object state(const Py::Tuple& args)
    {
        long id = 0;
        if (!PyArg_ParseTuple(args.ptr(), "l", &id)) {
            throw Py::Exception();
        }
        switch (pool().state(id)) {
            case WorkerPool::State::Queued:
                return Py::String("Queued");
            case WorkerPool::State::Running:
                return Py::String("Running");
            default:
                return Py::String("Unknown");
        }
    }

    Py::Object result(const Py::Tuple& args)
    {
        long id = 0;
        if (!PyArg_ParseTuple(args.ptr(), "l", &id)) {
            throw Py::Exception();
        }
        auto& kept = keptResults()[&pool()];
        auto it = kept.find(id);
        if (it == kept.end()) {
            return Py::None();
        }
        auto& r = it->second;
        Py::Dict dict;
        dict.setItem("Id", Py::Long(r.id));
        dict.setItem("Kind", Py::String(r.kind));
        dict.setItem("Tag", Py::String(r.tag));
        dict.setItem("Status", Py::String(statusName(r.status)));
        dict.setItem("Error", Py::String(r.error));
        dict.setItem("Died", Py::Boolean(r.died));
        Py::List diedAt;
        for (auto& where : r.diedAt) {
            diedAt.append(Py::String(where));
        }
        dict.setItem("DiedAt", diedAt);
        dict.setItem("How", Py::String(r.how));
        dict.setItem("Stack", Py::String(r.stack));
        dict.setItem("CrashLog", Py::String(r.crashLog));
        Py::List messages;
        for (auto& m : r.messages) {
            Py::Dict item;
            item.setItem("Level", Py::String(levelName(m.level)));
            item.setItem("Notifier", Py::String(m.notifier));
            item.setItem("Text", Py::String(m.text));
            item.setItem("Worker", Py::Long(m.worker));
            messages.append(item);
        }
        dict.setItem("Messages", messages);
        dict.setItem("Output", fromJson(r.output));
        dict.setItem("File", Py::String(r.file));
        dict.setItem("Seconds", Py::Float(r.seconds));
        dict.setItem("Resident", Py::Long(static_cast<unsigned long>(r.resident)));
        kept.erase(it);
        return dict;
    }

    Py::Object cancel(const Py::Tuple& args)
    {
        const char* tag = "";
        if (!PyArg_ParseTuple(args.ptr(), "s", &tag)) {
            throw Py::Exception();
        }
        std::string which(tag);
        return Py::Long(static_cast<unsigned long>(
            pool().cancel([&which](const std::string& t) { return t == which; })));
    }

    Py::Object stop(const Py::Tuple& args)
    {
        const char* why = "stopped";
        if (!PyArg_ParseTuple(args.ptr(), "|s", &why)) {
            throw Py::Exception();
        }
        pool().stop(why);
        return Py::None();
    }

    Py::Object poll(const Py::Tuple& args)
    {
        int ms = 0;
        if (!PyArg_ParseTuple(args.ptr(), "|i", &ms)) {
            throw Py::Exception();
        }
        pool().poll(ms);
        return Py::None();
    }

    Py::Object wait(const Py::Tuple& args)
    {
        double seconds = -1;
        if (!PyArg_ParseTuple(args.ptr(), "|d", &seconds)) {
            throw Py::Exception();
        }
        // The GIL is kept: a job's client may be Python
        return Py::Boolean(pool().wait(seconds));
    }

    Py::Object info(const Py::Tuple&)
    {
        WorkerPool& p = pool();
        WorkerPool::Info i = p.info();
        Py::Dict dict;
        dict.setItem("Started", Py::Boolean(p.started()));
        dict.setItem("Workers", Py::Long(i.workers));
        dict.setItem("Limit", Py::Long(i.limit));
        dict.setItem("Spawned", Py::Long(i.spawned));
        dict.setItem("Adopted", Py::Long(i.adopted));
        dict.setItem("KeptOpen", Py::Long(i.keptOpen));
        dict.setItem("KeptOpenTimes", Py::Long(i.keptOpenTimes));
        dict.setItem("LetGo", Py::Long(i.letGo));
        dict.setItem("Stalled", Py::Long(i.stalled));
        dict.setItem("Spoiled", Py::Long(i.spoiled));
        dict.setItem("Busy", Py::Long(i.busy));
        dict.setItem("SideBySide", Py::Long(p.sideBySide()));
        dict.setItem("Queued", Py::Long(static_cast<unsigned long>(i.queued)));
        dict.setItem("Resident", Py::Long(static_cast<unsigned long>(i.resident)));
        dict.setItem("Done", Py::Long(i.done));
        dict.setItem("Failed", Py::Long(i.failed));
        dict.setItem("Reason", Py::String(i.reason));
        dict.setItem("Available", Py::Boolean(i.available));
        dict.setItem("Directory", Py::String(i.directory));
        dict.setItem("Copy", Py::String(i.copy));
        dict.setItem("Version", Py::Long(static_cast<long>(i.version)));
        dict.setItem("Stale", Py::Boolean(i.stale));
        dict.setItem("Moves", Py::Long(i.moves));
        dict.setItem("IdleCopies", Py::Long(i.idleCopies));
        Py::List copies;
        for (const auto& phases : i.copyPhases) {
            Py::List one;
            for (const auto& [name, value] : phases) {
                one.append(Py::TupleN(Py::String(name), Py::Float(value)));
            }
            copies.append(one);
        }
        dict.setItem("CopyPhases", copies);
        dict.setItem("BackgroundCopies", Py::Long(i.backgroundCopies));
        dict.setItem("AbandonedCopies", Py::Long(i.abandonedCopies));
        dict.setItem("CopyPending", Py::Boolean(i.copyPending));
        dict.setItem("Reopens", Py::Long(i.reopens));
        dict.setItem("Ended", Py::Long(i.ended));
        dict.setItem("Kept", Py::Long(i.kept));
        dict.setItem("StartSeconds", Py::Float(i.startSeconds));
        dict.setItem("EndAfter", Py::Float(i.endAfter));
        dict.setItem("Leases", Py::Long(i.leases));
        dict.setItem("LeasesAsked", Py::Long(i.leasesAsked));
        dict.setItem("ReadStore", Py::Boolean(i.readStore));
        dict.setItem("Blobs", Py::String(i.blobs));
        Py::List pids;
        for (long pid : i.pids) {
            pids.append(Py::Long(pid));
        }
        dict.setItem("Pids", pids);
        return dict;
    }

    Py::Object standby(const Py::Tuple&)
    {
        WorkerPool::StandbyInfo i = WorkerPool::standby();
        Py::Dict dict;
        dict.setItem("Pid", Py::Long(i.pid));
        dict.setItem("Connected", Py::Boolean(i.connected));
        dict.setItem("Started", Py::Long(i.started));
        dict.setItem("HandedOver", Py::Long(i.handedOver));
        dict.setItem("Retired", Py::Long(i.retired));
        return dict;
    }

    Py::Object memory(const Py::Tuple&)
    {
        WorkerPool::MemoryInfo i = WorkerPool::memory();
        Py::Dict dict;
        dict.setItem("Use", Py::Float(i.use));
        dict.setItem("Pressure", Py::Long(i.pressure));
        dict.setItem("KeepOpen", Py::Boolean(i.keepOpen));
        dict.setItem("Why", Py::String(i.why));
        return dict;
    }

    Document& document()
    {
        auto doc = GetApplication().getDocument(name.c_str());
        if (!doc) {
            throw Py::RuntimeError("the document is gone");
        }
        return *doc;
    }

    Py::Object recompute(const Py::Tuple& args)
    {
        PyObject* objs = Py_None;
        PyObject* force = Py_False;
        if (!PyArg_ParseTuple(args.ptr(), "|OO", &objs, &force)) {
            throw Py::Exception();
        }
        Document& doc = document();
        std::vector<DocumentObject*> list;
        if (objs != Py_None) {
            Py::Sequence seq(objs);
            for (Py::Sequence::size_type i = 0; i < seq.size(); ++i) {
                Py::Object item(seq[i]);
                if (!PyObject_TypeCheck(item.ptr(), &DocumentObjectPy::Type)) {
                    throw Py::TypeError("expected document objects");
                }
                list.push_back(static_cast<DocumentObjectPy*>(item.ptr())->getDocumentObjectPtr());
            }
        }
        return Py::Boolean(
            WorkerRecompute::start(doc, list, nullptr, PyObject_IsTrue(force) == 1));
    }

    Py::Object recomputing(const Py::Tuple&)
    {
        return Py::Boolean(WorkerRecompute::running(document()));
    }

    Py::Object recomputeProgress(const Py::Tuple&)
    {
        static const char* const stages[] = {"Queued", "Starting", "Opening", "Making", "Idle"};
        WorkerRecompute::Progress p = WorkerRecompute::progress(document());
        Py::Dict dict;
        dict.setItem("Running", Py::Boolean(p.running));
        dict.setItem("Applying", Py::Boolean(p.applying));
        dict.setItem("Parts", Py::Long(p.parts));
        dict.setItem("Results", Py::Long(p.results));
        dict.setItem("Seconds", Py::Float(p.seconds));
        Py::List workers;
        for (auto& w : p.workers) {
            Py::Dict item;
            item.setItem("Stage", Py::String(stages[static_cast<int>(w.stage)]));
            item.setItem("Worker", Py::Long(w.worker));
            item.setItem("Job", Py::Long(static_cast<long>(w.job)));
            item.setItem("At", Py::String(w.at));
            item.setItem("Done", Py::Long(w.done));
            item.setItem("Of", Py::Long(w.of));
            item.setItem("Seconds", Py::Float(w.seconds));
            workers.append(item);
        }
        dict.setItem("Workers", workers);
        return dict;
    }

    Py::Object waitRecompute(const Py::Tuple& args)
    {
        double seconds = -1;
        if (!PyArg_ParseTuple(args.ptr(), "|d", &seconds)) {
            throw Py::Exception();
        }
        return Py::Boolean(WorkerRecompute::wait(document(), seconds));
    }

    Py::Object cancelRecompute(const Py::Tuple& args)
    {
        const char* why = "cancelled";
        if (!PyArg_ParseTuple(args.ptr(), "|s", &why)) {
            throw Py::Exception();
        }
        WorkerRecompute::cancel(document(), why);
        return Py::None();
    }

    Py::Object expectedRecompute(const Py::Tuple& args)
    {
        WorkerRecompute::trackTimes();
        // Of what is touched, or of the objects given and what depends on them
        std::vector<DocumentObject*> objs;
        if (args.size() > 0) {
            Py::Sequence list(args[0]);
            for (Py_ssize_t k = 0; k < list.size(); ++k) {
                Py::Object item = list[k];
                if (!PyObject_TypeCheck(item.ptr(), &DocumentObjectPy::Type)) {
                    throw Py::TypeError("expectedRecompute takes a list of document objects");
                }
                objs.push_back(static_cast<DocumentObjectPy*>(item.ptr())->getDocumentObjectPtr());
            }
        }
        long unknown = 0;
        const double seconds = WorkerRecompute::expectedSeconds(document(), objs, &unknown);
        return Py::TupleN(Py::Float(seconds), Py::Long(unknown));
    }

    Py::Object recomputeInfo(const Py::Tuple&)
    {
        WorkerRecompute::Info i = WorkerRecompute::info(document());
        Py::Dict dict;
        dict.setItem("Running", Py::Boolean(i.running));
        dict.setItem("Started", Py::Long(i.started));
        dict.setItem("Applied", Py::Long(i.applied));
        dict.setItem("Borrowed", Py::Long(i.borrowed));
        dict.setItem("Cancelled", Py::Long(i.cancelled));
        dict.setItem("Failed", Py::Long(i.failed));
        dict.setItem("Unfit", Py::Long(i.unfit));
        dict.setItem("Objects", Py::Long(i.objects));
        dict.setItem("Supplied", Py::Long(i.supplied));
        dict.setItem("ExecutedHere", Py::Long(i.executedHere));
        dict.setItem("MadeHere", Py::Long(i.madeHere));
        dict.setItem("JoinedHere", Py::Long(i.joinedHere));
        dict.setItem("Unused", Py::Long(i.unused));
        dict.setItem("Inner", Py::Long(i.inner));
        Py::List here;
        for (auto& n : i.executedHereNames) {
            here.append(Py::String(n));
        }
        dict.setItem("ExecutedHereNames", here);
        Py::List wouldHere, wouldThere;
        for (auto& n : i.wouldRunHere) {
            wouldHere.append(Py::String(n));
        }
        for (auto& n : i.wouldRunThere) {
            wouldThere.append(Py::String(n));
        }
        dict.setItem("WouldRunHere", wouldHere);
        dict.setItem("WouldRunThere", wouldThere);
        Py::List faked;
        for (auto& f : i.faked) {
            Py::Dict d;
            d.setItem("Object", Py::String(f.object));
            d.setItem("Label", Py::String(f.label));
            d.setItem("Class", Py::String(f.cls));
            d.setItem("Used", Py::String(f.used));
            d.setItem("BuiltIn", Py::Boolean(f.builtin));
            faked.append(d);
        }
        dict.setItem("Faked", faked);
        dict.setItem("ById", Py::Boolean(i.byId));
        dict.setItem("ByContentWhy", Py::String(i.byContentWhy));
        dict.setItem("WorkerSeconds", Py::Float(i.workerSeconds));
        dict.setItem("ApplySeconds", Py::Float(i.applySeconds));
        Py::Dict times;
        times.setItem("Start", Py::Float(i.times.start));
        times.setItem("Queued", Py::Float(i.times.queued));
        times.setItem("Setup", Py::Float(i.times.setup));
        times.setItem("Job", Py::Float(i.times.job));
        times.setItem("Returned", Py::Float(i.times.returned));
        times.setItem("Held", Py::Float(i.times.held));
        times.setItem("Read", Py::Float(i.times.read));
        times.setItem("Apply", Py::Float(i.times.apply));
        times.setItem("Total", Py::Float(i.times.total));
        dict.setItem("Times", times);
        dict.setItem("Bytes", Py::Long(static_cast<unsigned long>(i.bytes)));
        dict.setItem("Reason", Py::String(i.reason));
        Py::List crashed;
        for (auto& n : i.crashed) {
            crashed.append(Py::String(n));
        }
        dict.setItem("Crashed", crashed);
        Py::List risky;
        for (auto& n : i.risky) {
            risky.append(Py::String(n));
        }
        dict.setItem("Risky", risky);
        dict.setItem("HandedOver", Py::Long(i.handedOver));
        dict.setItem("Split", Py::Long(i.split));
        dict.setItem("SplitWorkers", Py::Long(i.splitWorkers));
        dict.setItem("SplitStartWeighed", Py::Float(i.splitStartWeighed));
        dict.setItem("SplitSaving", Py::Float(i.splitSaving));
        Py::Tuple parts(i.splitObjects.size());
        for (std::size_t k = 0; k < i.splitObjects.size(); ++k) {
            parts.setItem(k, Py::Long(i.splitObjects[k]));
        }
        dict.setItem("SplitObjects", parts);
        dict.setItem("SplitJoins", Py::Long(i.splitJoins));
        dict.setItem("SuppliedSecond", Py::Long(i.suppliedSecond));
        dict.setItem("LeftOut", Py::Long(i.leftOut));
        return dict;
    }

private:
    std::string name;
};

}  // namespace

PyObject* WorkerPool::pyObject(Document& doc)
{
    static bool ready = false;
    if (!ready) {
        ready = true;
        WorkerPoolPy::init_type();
    }
    WorkerPool::of(doc);
    return new WorkerPoolPy(doc.getName());
}
