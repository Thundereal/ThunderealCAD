/***************************************************************************
 *   Copyright (c) 2015 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
# include <chrono>
# include <optional>
# include <sstream>
# include <QAbstractSpinBox>
# include <QByteArray>
# include <QComboBox>
# include <QDataStream>
# include <QFileInfo>
# include <QFileOpenEvent>
# include <QSessionManager>
# include <QTimer>
# include <QMdiSubWindow>
# include <QMessageBox>
#endif

#if defined(_WIN32)
# include <cstring>
# include <windows.h>
#endif

#include <QAction>
#include <QActionEvent>
#include <QDockWidget>
#include <QMenu>
#include <QToolButton>
#include <QLocalServer>
#include <QLocalSocket>

#if defined(Q_OS_UNIX)
# include <sys/types.h>
# include <ctime>
# include <unistd.h>
#endif

#if defined(__linux__)
# include <atomic>
# include <chrono>
# include <thread>
# include <csignal>
# include <execinfo.h>
# include <pthread.h>
#endif

#include <App/Actor.h>
#include <App/Application.h>
#include <App/DocumentParams.h>
#include <Base/Console.h>
#include <Base/CrashLog.h>
#include <Base/CrashWatchdog.h>
#include <Base/Exception.h>
#include <Base/Tools.h>

#include "GuiApplication.h"
#include "Application.h"
#include "Control.h"
#include "Document.h"
#include <App/Document.h>
#include "MDIView.h"
#include "View3DInventorViewer.h"
#include "MainWindow.h"
#include "RenderParams.h"
#include "SpaceballEvent.h"
#include "TaskView/TaskPanelHost.h"
#include "ViewArea.h"


using namespace Gui;

namespace {
/// A tool button whose own action changes is to keep one connection to it,
/// not one more for every change. Qt 6.11.2's QToolButton::actionEvent
/// answers ActionChanged with setDefaultAction() of the same action, which
/// skips the disconnect (the action did not change) but connects
/// QAction::changed to QToolButtonPrivate::onDefaultActionChanged once more,
/// not as a unique connection (QTBUG-147826, fixed upstream in qtbase
/// 4b30fc623b, 2026-07-29). Every enable/disable flip MainWindow's
/// _updateActions makes thus added one connection per button that shows the
/// action, for the whole session: measured on 6.11.2, a box selected and
/// cleared 1000 times left Std_Copy's changed() with 1006 receivers (6 at
/// start), and one flip of an action with 10000 of them cost 202 us against
/// 1 us -- about 20 ns per stale connection, paid on every later change.
///
/// So the connection goes first and Qt makes the one again. Only where Qt
/// does make it: the button's default action is the changed one and neither
/// it nor the button has a menu (QToolButtonPrivate::hasMenu(), read through
/// the public calls). Qt also skips it when the popup mode was set by hand,
/// a flag it keeps private; the slot then does nothing (it only sets that
/// mode, and only when not set by hand), so dropping it there loses nothing.
/// Qt's slot is private and cannot be named, so EVERY connection from the
/// action's changed() to the button goes: a connection of our own from an
/// action's changed() to a tool button that shows it takes another context
/// object (OverlayTabWidget::createTitleButton's).
/// For workbench and addon authors, in C++ or Python: a slot on a tool button
/// (or a lambda with the button as its context) connected to the changed()
/// of the button's own default action is dropped at that action's next
/// change -- connect it to another object (a QObject made as the button's
/// child will do), or to the action's toggled() or triggered() instead.
/// On a Qt that carries the fix this is a disconnect and a connect per change.
/// Remove when the env's Qt carries the fix.
void keepOneDefaultActionConnection(QObject *receiver, QEvent *event)
{
    auto button = qobject_cast<QToolButton*>(receiver);
    if (!button)
        return;
    QAction *action = static_cast<QActionEvent*>(event)->action();
    if (!action || button->defaultAction() != action || action->menu() || button->menu()
            || button->actions().size() > 1)
        return;
    QObject::disconnect(action, &QAction::changed, button, nullptr);
}

/// The view provider in edit an event to \a obj works on: that of the
/// edit's dialog it is part of, else that of the editing 3D view it is in
/// -- an editor laid over the view -- or of the view of its own an edit
/// runs in, a TechDraw page (docs/HandsOnQueue.md entry 232)
ViewProvider *editOfReceiver(QObject *obj)
{
    if (ViewProvider *vp = Control().editViewProviderOf(obj))
        return vp;
    for (QObject *o = obj; o; o = o->parent()) {
        // Not dynamic_cast: what has the keyboard inside a page of Qt
        // WebEngine has no type information, and that crashes on it
        if (auto viewer = qobject_cast<View3DInventorViewer*>(o))
            return viewer->getEditingViewProvider();
        if (auto view = qobject_cast<MDIView*>(o)) {
            Gui::Document *doc = view->getGuiDocument();
            return doc ? doc->editViewProviderIn(view) : nullptr;
        }
    }
    return nullptr;
}

/// The document an input to \a receiver is to (docs/MultiViewEdit.md sec
/// 12.2 rule 4): of the view it is in, else of the view the dialog it is
/// part of belongs to, else of the view handled now -- a menu's, a
/// toolbar's, the console's.
App::Document *inputDocumentOf(QObject *receiver)
{
    for (QObject *o = receiver; o; o = o->parent()) {
        if (auto view = qobject_cast<MDIView*>(o)) {
            Gui::Document *doc = view->getGuiDocument();
            return doc ? doc->getDocument() : nullptr;
        }
    }
    TaskOwner owner = Control().ownerOfContent(receiver);
    if (owner.isNull())
        owner = TaskOwner::current();
    Gui::Document *doc = owner.document();
    return doc ? doc->getDocument() : nullptr;
}

/// Whether \a receiver is the Python console: a line typed there is a
/// script's, no input's group (sec 12.2 rule 1)
bool isConsoleInput(QObject *receiver)
{
    for (QObject *o = receiver; o; o = o->parent()) {
        if (o->inherits("Gui::PythonConsole"))
            return true;
    }
    return false;
}

/// The number of the view shown in \a view: a document's tab with no view in
/// it yet, or no longer, is none of its views (activeSubView() gives the tab)
int shownViewOf(MDIView *view)
{
    MDIView *shown = view ? view->activeSubView() : nullptr;
    return shown && !qobject_cast<ViewArea*>(shown) ? shown->undoViewId() : 0;
}

/** The view the input to \a receiver went to (docs/MultiViewEdit.md sec
 * 12.9), MDIView::undoViewId(): the view it is in; a task panel's, the view
 * of its dialog; none for the Python console, the tree, the property view
 * and any other dock; the active view's for the rest -- a toolbar, a menu,
 * a shortcut.
 */
int inputViewOf(QObject *receiver)
{
    for (QObject *o = receiver; o; o = o->parent()) {
        if (auto view = qobject_cast<MDIView*>(o))
            return shownViewOf(view);
        if (o->inherits("Gui::PythonConsole"))
            return 0;
    }
    TaskOwner owner = Control().ownerOfContent(receiver);
    if (!owner.isNull()) {
        MDIView *view = owner.mdiView();
        return view ? view->undoViewId() : 0;
    }
    for (QObject *o = receiver; o; o = o->parent()) {
        if (o->inherits("Gui::TaskView::TaskView"))
            break;
        if (qobject_cast<QDockWidget*>(o))
            return 0;
    }
    MDIView *view = getMainWindow() ? getMainWindow()->activeWindow() : nullptr;
    return shownViewOf(view);
}

/** A mouse move's view, and only that (docs/MultiViewEdit.md sec 12.9,
 * register 646): a tool that opens or renames its step as the pointer moves
 * -- TechDraw's dimension tool, choosing the dimension it places -- books it
 * to the view under the pointer. A move is no input of its own: no group, no
 * document, and the view is put back once it is handled. Kept cheap, as
 * moves come often: the receiver's parents walked to a view, nothing else.
 */
class InputViewScope
{
public:
    explicit InputViewScope(QObject *receiver)
        : prev(App::GetApplication().getInputView())
    {
        for (QObject *o = receiver; o; o = o->parent()) {
            if (auto view = qobject_cast<MDIView*>(o)) {
                App::GetApplication().setInputView(shownViewOf(view));
                set = true;
                return;
            }
        }
    }
    ~InputViewScope()
    {
        if (set)
            App::GetApplication().setInputView(prev);
    }
    InputViewScope(const InputViewScope&) = delete;
    InputViewScope& operator=(const InputViewScope&) = delete;

private:
    int prev;
    bool set = false;
};

/// What keeps a step past its input's group that only the Gui knows (sec
/// 12.2 rule 5): a mouse button down -- a drag, closed on the release --
/// an open task dialog, an edit
bool groupStepHeld()
{
    if (QApplication::mouseButtons() != Qt::NoButton)
        return true;
    if (Control().hasOpenDialog())
        return true;
    return !Application::Instance->editDocuments().empty();
}

/// The end of an input's group: the step it left open, that nothing
/// holds, is committed (sec 12.2 rule 1)
void endInputGroup()
{
    if (!App::DocumentParams::getUndoGroupByInput() || groupStepHeld())
        return;
    try {
        App::GetApplication().closeGroupStep();
    }
    catch (Base::Exception &e) {
        e.ReportException();
    }
    catch (...) {
    }
}

int notifyDepth = 0;

struct NotifyDepth
{
    NotifyDepth() { ++notifyDepth; }
    ~NotifyDepth() { --notifyDepth; }
};

/** An input being handled: the application's input document and group
 * while it is (App::Application::setInputDocument, setInputGroup). Qt
 * hands a widget's input on from its window, one inside the other: the
 * outermost starts the group, the innermost names the document, and the
 * outermost ends both. One the event loop delivered keeps them until the
 * work it queued has run; one sent from another event's handling -- a
 * test's timer -- gives back what was there when it returns. Its group
 * ends after that work either way, unless another input came first: then
 * that one's end is its end too.
 */
class InputDocumentScope
{
public:
    explicit InputDocumentScope(QObject *receiver)
        : outer(current)
        , prevGroup(App::GetApplication().getInputGroup())
        , prevView(App::GetApplication().getInputView())
    {
        if (auto prevDoc = App::GetApplication().getInputDocument())
            prev = prevDoc->getName();
        current = this;
        App::GetApplication().setInputDocument(inputDocumentOf(receiver));
        App::GetApplication().setInputView(inputViewOf(receiver));
        if (!outer)
            ++group;
        App::GetApplication().setInputGroup(isConsoleInput(receiver) ? 0 : group);
        ++serial;
    }
    ~InputDocumentScope()
    {
        current = outer;
        if (outer)
            return;
        const bool nested = notifyDepth > 1;
        if (nested) {
            App::GetApplication().setInputDocument(
                prev.empty() ? nullptr : App::GetApplication().getDocument(prev.c_str()));
            App::GetApplication().setInputGroup(prevGroup);
            App::GetApplication().setInputView(prevView);
        }
        // After the 0-timers its work queued, which were queued first
        const int mine = serial;
        QTimer::singleShot(0, [mine, nested]() {
            if (serial != mine)
                return;
            if (!nested) {
                App::GetApplication().setInputDocument(nullptr);
                App::GetApplication().setInputGroup(0);
                App::GetApplication().setInputView(0);
            }
            endInputGroup();
        });
    }
    InputDocumentScope(const InputDocumentScope&) = delete;
    InputDocumentScope& operator=(const InputDocumentScope&) = delete;

private:
    static inline InputDocumentScope *current = nullptr;
    static inline int serial = 0;
    static inline int group = 0;
    InputDocumentScope *outer;
    int prevGroup;
    int prevView;
    std::string prev;
};
}

#if defined(_WIN32)
namespace {
/* The process is ending: ExitProcess -- an os._exit, the guard of a GUI test
 * run past its time, exit() with the application still up -- has ended every
 * other thread and is telling each DLL, newest first. What a DLL loaded after
 * this one held is gone by then: shiboken6's table of Python wrappers, Qt's
 * platform plugin. Qt6Core, loaded before this one, is told after it, and its
 * cleanup of the main thread then delivers the events still posted -- the
 * deletes of a page closed a moment before -- and their delivery reached what
 * was gone: an access violation, and the process ended 0xC0000005 with a crash
 * log instead of its own code (register 455). Nothing is delivered from here
 * on. A normal quit ends the application before the process, with nothing
 * left to deliver, so it never reaches this.
 */
bool processEnding = false;

/// processEnding, or earlier: the loader has begun telling the DLLs the
/// process is ending (ntdll's RtlDllShutdownInProgress, looked up once).
/// For the fault filter; notify() reads the bool alone.
bool processEndingNow()
{
    using ShutdownInProgress = BOOLEAN(NTAPI*)();
    static const auto inProgress = reinterpret_cast<ShutdownInProgress>(
        GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlDllShutdownInProgress"));
    return processEnding || (inProgress && inProgress());
}

/// teardown-faults.log beside the crash logs, its path made while the program
/// runs: when a fault in the process's teardown is written there, nothing but
/// kernel32 is called -- the C runtime, Base and Qt may be gone by then
wchar_t teardownLog[1024] = {};

void setTeardownLog(const std::string& dir)
{
    const std::string path = dir + "teardown-faults.log";
    const int room = static_cast<int>(sizeof(teardownLog) / sizeof(teardownLog[0]));
    if (!MultiByteToWideChar(CP_UTF8, 0, path.c_str(), -1, teardownLog, room)) {
        teardownLog[0] = 0;
    }
}

/// A line built without the C runtime
struct RawLine
{
    char text[600];
    int size = 0;

    void put(const char* s)
    {
        while (*s && size < static_cast<int>(sizeof(text))) {
            text[size++] = *s++;
        }
    }
    void number(unsigned long long value, unsigned base, int width = 1)
    {
        char digits[24];
        int n = 0;
        do {
            digits[n++] = "0123456789abcdef"[value % base];
            value /= base;
        } while (value && n < 24);
        while (n < width && n < 24) {
            digits[n++] = '0';
        }
        while (n && size < static_cast<int>(sizeof(text))) {
            text[size++] = digits[--n];
        }
    }
};

/// One line: when, the exception, where (module+offset), and the code the
/// process was asked to end with
void writeTeardownFault(const EXCEPTION_RECORD* record, DWORD code)
{
    if (!teardownLog[0]) {
        return;
    }
    RawLine line;
    SYSTEMTIME now;
    GetLocalTime(&now);
    line.number(now.wYear, 10, 4);
    line.put("-");
    line.number(now.wMonth, 10, 2);
    line.put("-");
    line.number(now.wDay, 10, 2);
    line.put(" ");
    line.number(now.wHour, 10, 2);
    line.put(":");
    line.number(now.wMinute, 10, 2);
    line.put(":");
    line.number(now.wSecond, 10, 2);
    line.put(" fault in the process's teardown: exception 0x");
    line.number(record->ExceptionCode, 16);
    line.put(" at ");
    const auto address = reinterpret_cast<ULONG_PTR>(record->ExceptionAddress);
    HMODULE module = nullptr;
    wchar_t path[MAX_PATH];
    DWORD length = 0;
    if (GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS
                               | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           static_cast<LPCWSTR>(record->ExceptionAddress),
                           &module)) {
        length = GetModuleFileNameW(module, path, MAX_PATH);
    }
    if (length) {
        const wchar_t* name = path;
        for (DWORD i = 0; i < length; ++i) {
            if (path[i] == L'\\' || path[i] == L'/') {
                name = path + i + 1;
            }
        }
        char utf8[MAX_PATH * 3];
        if (WideCharToMultiByte(CP_UTF8, 0, name, -1, utf8, sizeof(utf8), nullptr, nullptr) > 0) {
            line.put(utf8);
        }
        line.put("+0x");
        line.number(address - reinterpret_cast<ULONG_PTR>(module), 16);
    }
    else {
        line.put("0x");
        line.number(address, 16);
    }
    line.put(", exit code asked ");
    line.number(code, 10);
    line.put("\r\n");
    HANDLE file = CreateFileW(teardownLog, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file != INVALID_HANDLE_VALUE) {
        DWORD written = 0;
        WriteFile(file, line.text, static_cast<DWORD>(line.size), &written, nullptr);
        CloseHandle(file);
    }
}
}  // namespace

// lpReserved is not null when the process is ending, null for a FreeLibrary
extern "C" BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID reserved)
{
    if (reason == DLL_PROCESS_DETACH && reserved)
        processEnding = true;
    return TRUE;
}
#endif

namespace {
#if defined(__linux__)
/// A mid-flight stack sampler for slow paint dispatches.
///
/// Every bracket inside the paint path -- renderScene's FrameOutside
/// spans, the publish stage timers, the backend's own frame account --
/// reports single-digit milliseconds while the paint dispatch above
/// them reports hundreds, so the cost sits in code nobody bracketed,
/// and only a stack taken WHILE the paint runs can name it. A watchdog
/// thread watches the dispatch the tracer below armed; once the paint
/// outlives the slow threshold the GUI thread is signalled and the
/// handler writes a backtrace to stderr. Samples repeat once per
/// threshold until the dispatch ends (capped), so a long paint yields
/// a small profile rather than one guess.
///
/// Signal-context rules: the handler calls only write(),
/// ::backtrace() and ::backtrace_symbols_fd() (both async-signal-safe
/// in glibc once primed); the constructor primes the unwinder on the
/// GUI thread first, so the handler never takes glibc's one-time init
/// lock. The watchdog reads no RenderParams -- the arming dispatch
/// snapshots the threshold into an atomic, so the worker touches only
/// this struct's atomics.
struct PaintSampler {
    std::atomic<long long> startNs {0};
    std::atomic<long long> thresholdMs {0};
    std::atomic<int> taken {0};
    pthread_t guiThread {};
    static constexpr int maxSamples = 4;

    static PaintSampler& instance()
    {
        static PaintSampler self;
        return self;
    }

    static void onSignal(int)
    {
        static const char head[] = "slow paint sample:\n";
        const ssize_t w = ::write(2, head, sizeof(head) - 1);
        (void)w;
        void* frames[48];
        const int n = ::backtrace(frames, 48);
        ::backtrace_symbols_fd(frames, n, 2);
    }

    PaintSampler()
        : guiThread(::pthread_self())
    {
        // Prime the unwinder outside signal context (its first call
        // initializes libgcc's unwind tables under a lock).
        void* frames[2];
        ::backtrace(frames, 2);
        struct sigaction sa {};
        sa.sa_handler = &onSignal;
        ::sigemptyset(&sa.sa_mask);
        sa.sa_flags = SA_RESTART;
        ::sigaction(SIGRTMIN + 7, &sa, nullptr);
        std::thread([this]() { run(); }).detach();
    }

    void run()
    {
        for (;;) {
            std::this_thread::sleep_for(std::chrono::milliseconds(25));
            const long long t0 = startNs.load(std::memory_order_acquire);
            if (!t0)
                continue;
            const long long limit = thresholdMs.load(std::memory_order_relaxed);
            if (limit <= 0)
                continue;
            const long long elapsedMs =
                (std::chrono::duration_cast<std::chrono::nanoseconds>(
                     std::chrono::steady_clock::now().time_since_epoch())
                     .count()
                 - t0)
                / 1000000;
            int had = taken.load(std::memory_order_relaxed);
            if (had >= maxSamples || elapsedMs < limit * (had + 1))
                continue;
            // The CAS keeps one signal per due sample if the paint ends
            // (and a new one arms) between the check and the kill.
            if (taken.compare_exchange_strong(had, had + 1))
                ::pthread_kill(guiThread, SIGRTMIN + 7);
        }
    }

    /// Returns false when another paint already holds the sampler (a
    /// nested paint keeps the outer clock running rather than resetting
    /// it); the caller only disarms what it armed.
    bool arm(long long limitMs)
    {
        long long expected = 0;
        const long long now =
            std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now().time_since_epoch())
                .count();
        // Threshold and count are only touched once this arm owns the
        // sampler, or a nested paint would reset the outer one's cap.
        thresholdMs.store(limitMs, std::memory_order_relaxed);
        if (!startNs.compare_exchange_strong(expected, now,
                                             std::memory_order_release,
                                             std::memory_order_relaxed))
            return false;
        taken.store(0, std::memory_order_relaxed);
        return true;
    }

    void disarm()
    {
        startNs.store(0, std::memory_order_release);
    }
};
#endif

/// Which single event-loop dispatch a GUI stall IS (armed by LevelDebug
/// with Render_LevelSlowBuildMS as the threshold). The interactivity
/// gate measures gaps between timer firings, and the landing pump and
/// the visual builds time themselves -- but a measured gap larger than
/// every measured turn means the stall is a dispatch nobody bracketed,
/// and this is the one place every dispatch passes through.
///
/// Reported at EVERY nesting depth, depth on the line: a blocking
/// script pumps the loop from inside its own dispatch (the measured
/// case: a whole 180s harness ran as ONE outermost meta-call, and an
/// outermost-only trace saw nothing inside it), so the innermost slow
/// line is the owner and its ancestors are the pumps it ran under.
///
/// The receiver's identity is captured up front: an event handler may
/// destroy its own receiver (a close, a deleteLater drain), so nothing
/// may touch the pointer after the dispatch. The class name is a
/// pointer into the static meta object and outlives the instance.
struct SlowDispatchTrace {
    static thread_local int depth;
    const bool armed;
    int myDepth = 0;
    int eventType = 0;
    bool paintArmed = false;
    const char *className = nullptr;
    QString objectName;
    std::chrono::steady_clock::time_point start;
    SlowDispatchTrace(QObject *receiver, QEvent *event)
        : armed(Gui::RenderParams::getLevelDebug()
                && Gui::RenderParams::getLevelSlowBuildMS() > 0)
    {
        myDepth = depth++;
        if (!armed)
            return;
        eventType = int(event->type());
        className = receiver->metaObject()->className();
        objectName = receiver->objectName();
        start = std::chrono::steady_clock::now();
#if defined(__linux__)
        // Paint dispatches get the stack sampler: their cost has no
        // in-code bracket left to name it (widget paints only run on
        // the GUI thread, so pthread_self() in the ctor is the right
        // thread to signal).
        if (event->type() == QEvent::Paint)
            paintArmed = PaintSampler::instance().arm(
                Gui::RenderParams::getLevelSlowBuildMS());
#endif
    }
    ~SlowDispatchTrace()
    {
        --depth;
        if (!armed)
            return;
#if defined(__linux__)
        if (paintArmed)
            PaintSampler::instance().disarm();
#endif
        const double ms = std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - start).count();
        if (ms < double(Gui::RenderParams::getLevelSlowBuildMS()))
            return;
        Base::Console().Message(
            "slow dispatch: depth %d %.0fms event %d to %s (%s)\n",
            myDepth, ms, eventType, className,
            objectName.isEmpty() ? "-" : qPrintable(objectName));
    }
};
thread_local int SlowDispatchTrace::depth = 0;
}

namespace
{

/** Record an exception that reached the event loop, in the run's crash log.
 *
 * Nothing should ever throw this far. notify() is the last boundary before Qt,
 * and Qt frames cannot be unwound through safely, so every arrival here is a
 * leak worth a record even when the application carries on afterwards.
 * Severity separates the two cases: Fatal for the ones that mean the process is
 * already damaged and is only still standing because a fault was turned into an
 * exception, Caught for a leak that was survivable.
 *
 * Deliberately no stack walk. By the time a catch body runs the stack is
 * already unwound, so walking it here would only ever describe notify() itself
 * -- never where the exception came from. What does identify the origin is the
 * exception's own file/line, which the THROWM family records at the throw site
 * for free.
 */
void logNotifyException(Base::CrashLog::Severity severity,
                        const char* type,
                        const Base::Exception* exc,
                        const char* what,
                        QObject* receiver,
                        QEvent* event)
{
    std::ostringstream headline;
    headline << type;
    if (what && *what) {
        headline << ": " << what;
    }
    Base::CrashLog::Entry entry(severity, headline.str());

    std::ostringstream where;
    where << "  event type " << (event ? static_cast<int>(event->type()) : -1) << ", receiver "
          << (receiver ? receiver->metaObject()->className() : "<null>");
    if (receiver && !receiver->objectName().isEmpty()) {
        where << " '" << receiver->objectName().toUtf8().constData() << '\'';
    }
    where << '\n';
    entry.line(where.str());

    // A bare `throw Base::Xxx(...)` leaves these empty, which is worth seeing
    // as plainly as the alternative -- it says the throw site is unrecorded.
    if (exc && !exc->getFile().empty()) {
        std::ostringstream origin;
        origin << "  thrown at " << exc->getFile() << ':' << exc->getLine() << " ("
               << exc->getFunction() << ")\n";
        entry.line(origin.str());
    }
}

#if defined(_MSC_VER)
/* A native fault -- an access violation and its kin, an SEH exception rather
 * than a C++ one -- inside an event handler.
 *
 * notify()'s catch (...) never sees one: the tree is built with /EHsc, where
 * C++ handlers catch C++ exceptions only. Left alone, the fault searches on
 * past Qt and user32 for whoever claims it. Normally nobody does, and it
 * reaches the top-level crash handler (MyCrashHandlerExceptionFilter in
 * MainGui.cpp: crash.dmp, crash.log). But whatever hooks the window procedure
 * sits further out and can claim it first: on a box running the Digital
 * Guardian agent, dgapi64.dll subclasses the windows, its frame handler takes
 * the fault and unwinds to its own frame, and the event loop runs on as if
 * the handler had returned -- a Python call that never comes back, and state
 * the fault left half written. That made an OCCT STEP writer crash look like
 * a hang (OCCT tests/occ-issues local05; caught under cdb, the RtlUnwindEx
 * that discarded it was dgapi64's).
 *
 * So the decision is taken here, innermost of all of them: a fault that
 * reaches notify() is fatal. It is recorded, handed to the crash handler as if
 * nothing had claimed it, and the process ends. A fault something below means
 * to survive -- ctypes' guarded calls, a driver probing memory -- is claimed
 * in a frame below this one and never gets here.
 */
bool isFatalNativeException(DWORD code)
{
    switch (code) {
        case EXCEPTION_ACCESS_VIOLATION:
        case EXCEPTION_IN_PAGE_ERROR:
        case EXCEPTION_ILLEGAL_INSTRUCTION:
        case EXCEPTION_PRIV_INSTRUCTION:
        case EXCEPTION_STACK_OVERFLOW:
        case EXCEPTION_INT_DIVIDE_BY_ZERO:
        case EXCEPTION_ARRAY_BOUNDS_EXCEEDED:
        case EXCEPTION_DATATYPE_MISALIGNMENT:
        case EXCEPTION_NONCONTINUABLE_EXCEPTION:
        case 0xC0000374:  // STATUS_HEAP_CORRUPTION, from ntstatus.h
            return true;
        default:
            return false;
    }
}

void recordNativeFault(const EXCEPTION_RECORD* record, QObject* receiver, QEvent* event)
{
    std::ostringstream headline;
    headline << "native exception 0x" << std::hex << record->ExceptionCode << " at "
             << record->ExceptionAddress;
    HMODULE module = nullptr;
    char path[MAX_PATH] = {};
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS
                               | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           static_cast<LPCSTR>(record->ExceptionAddress),
                           &module)
        && GetModuleFileNameA(module, path, MAX_PATH)) {
        const char* name = strrchr(path, '\\');
        headline << " (" << (name ? name + 1 : path) << "+0x"
                 << (static_cast<const char*>(record->ExceptionAddress)
                     - reinterpret_cast<const char*>(module))
                 << ')';
    }
    if (record->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && record->NumberParameters >= 2) {
        const ULONG_PTR op = record->ExceptionInformation[0];
        headline << ", " << (op == 0 ? "reading" : op == 1 ? "writing" : "executing") << " 0x"
                 << record->ExceptionInformation[1];
    }
    logNotifyException(Base::CrashLog::Severity::Fatal, headline.str().c_str(), nullptr, "",
                       receiver, event);
}

/// recordNativeFault() under a guard of its own: the receiver may be what the
/// fault corrupted, and a second fault raised while the filter below runs
/// would be offered to that same filter again.
void recordNativeFaultGuarded(const EXCEPTION_RECORD* record, QObject* receiver, QEvent* event)
{
    __try {
        recordNativeFault(record, receiver, event);
    }
    __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

LONG notifyFaultFilter(EXCEPTION_POINTERS* info, QObject* receiver, QEvent* event)
{
    // A C++ exception (0xE06D7363) and anything not a fault go on to
    // notify()'s catch clauses, or out, as before.
    if (!isFatalNativeException(info->ExceptionRecord->ExceptionCode)) {
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // A fault in a DLL's own teardown, the process already asked to end:
    // ExitProcess tells shiboken6 it is going before FreeCADGui, and the
    // destructor of its table of Python wrappers destroys the ones left and
    // can fault doing so (Shiboken::BindingManager::releaseWrapper) -- reached
    // here when the end was asked from inside an event, an os._exit in a
    // timer's slot. The program said how it ends: it ends so, the fault one
    // line of teardown-faults.log beside the crash logs, written with kernel32
    // alone -- a teardown bug of our own stays on record (register 455). Not
    // under a debugger, which is shown the fault.
    if (!IsDebuggerPresent() && processEndingNow()) {
        DWORD code = 0;
        if (!GetExitCodeProcess(GetCurrentProcess(), &code) || code == STILL_ACTIVE) {
            code = info->ExceptionRecord->ExceptionCode;
        }
        writeTeardownFault(info->ExceptionRecord, code);
        TerminateProcess(GetCurrentProcess(), code);
    }
    // The dump and the deadline first (Base/CrashWatchdog.h): the record
    // below allocates and takes the loader lock (GetModuleHandleEx), and the
    // top-level filter's dump used to come only after it
    Base::CrashWatchdog::crashed(info, info->ExceptionRecord->ExceptionCode);
    recordNativeFaultGuarded(info->ExceptionRecord, receiver, event);
    if (!IsDebuggerPresent()) {
        // What an unclaimed fault gets: the top-level filter (the crash
        // handler's dump and log), then Windows Error Reporting.
        UnhandledExceptionFilter(info);
        TerminateProcess(GetCurrentProcess(), info->ExceptionRecord->ExceptionCode);
    }
    // Under a debugger: stop there, in the fault's own context, instead of
    // letting a hook further out claim the second chance.
    RaiseFailFastException(info->ExceptionRecord, info->ContextRecord, 0);
    return EXCEPTION_EXECUTE_HANDLER;
}
#endif

}  // namespace

GUIApplication::GUIApplication(int & argc, char ** argv)
    : GUIApplicationNativeEventAware(argc, argv)
{
    connect(this, &GUIApplication::commitDataRequest,
            this, &GUIApplication::commitData, Qt::DirectConnection);
#if defined(_WIN32)
    setTeardownLog(App::Application::getUserAppDataDir());
#endif
#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
    setFallbackSessionManagementEnabled(false);
#endif
}

GUIApplication::~GUIApplication() = default;

void GUIApplication::exitWith(const Base::SystemExitException& e)
{
    if (auto app = qobject_cast<GUIApplication*>(QCoreApplication::instance())) {
        app->caughtException = std::make_shared<Base::SystemExitException>(e);
    }
    QCoreApplication::exit(e.getExitCode());
}

bool GUIApplication::dispatchEvent(QObject * receiver, QEvent * event)
{
    if (event->type() == Spaceball::ButtonEvent::ButtonEventType ||
        event->type() == Spaceball::MotionEvent::MotionEventType)
        return processSpaceballEvent(receiver, event);
    // One integer compare for every other event
    if (event->type() == QEvent::ActionChanged)
        keepOneDefaultActionConnection(receiver, event);
    // A task panel in its view, used while another view is the active
    // one, is handled as its own view (docs/TaskPanelPerView.md sec 12.5).
    // One test of a counter while no view hosts a panel.
    TaskView::TaskPageEventScope pageScope(receiver, event);
    return QApplication::notify(receiver, event);
}

#if defined(_MSC_VER)
// No object with a destructor in here: /EHsc refuses __try beside one (C2712).
bool GUIApplication::guardedDispatch(GUIApplication * app, QObject * receiver, QEvent * event)
{
    __try {
        return app->dispatchEvent(receiver, event);
    }
    __except (notifyFaultFilter(GetExceptionInformation(), receiver, event)) {
        return false;  // not reached: the filter ends the process
    }
}
#endif

void GUIApplication::warnUnstable(const QString& title, const QString& what)
{
    // A crash the application caught and survived: it runs on, but in no
    // stable state, and the user is to know it (docs/HandsOnQueue.md entry
    // 187, the reporter 2026-10-19 16:07: "There is nothing to tell the user a
    // crash happend while the application is actually not in a stable
    // state"). One box at a time: a second fault while it is up is logged.
    static bool showing = false;
    if (showing)
        return;
    Base::StateLocker guard(showing);
    QString text = QObject::tr(
        "A crash was caught. The application is still running, but it is no "
        "longer in a stable state.\n\n"
        "Save your work under a NEW file name, then restart the application.");
    if (!what.isEmpty())
        text += QStringLiteral("\n\n") + what;
    const std::string log = Base::CrashLog::fileName();
    if (!log.empty())
        text += QStringLiteral("\n\n") + QObject::tr("Details are in %1").arg(QString::fromUtf8(log.c_str()));
    QMessageBox::critical(getMainWindow(), title, text);
}

bool GUIApplication::notify (QObject * receiver, QEvent * event)
{
#if defined(_WIN32)
    if (processEnding)
        return false;
#endif
    if (!receiver) {
        Base::Console().Log("GUIApplication::notify: Unexpected null receiver, event type: %d\n",
            (int)event->type());
        return false;
    }
    SlowDispatchTrace slowTrace(receiver, event);
    NotifyDepth depth;
    // The desktop user's own input is the desktop user's
    // (docs/TransactionLogJournal.md sec 30.3 S.b): an event the window system
    // delivers while a client's operation spins an event loop of its own --
    // a dialog it opened -- is not that client's.
    std::optional<App::ActorScope> own;
    if (event->spontaneous() && App::ActorScope::current())
        own.emplace(std::shared_ptr<const App::Actor>());
    // Whose edit what this event opens is a step of (docs/HandsOnQueue.md
    // entry 232): input to an edit's dialog is that edit's; a timer or a
    // queued call is nobody's, even run inside an edit's event -- a menu's
    // or a dialog's loop.
    std::optional<EditStepScope> editStep;
    switch (event->type()) {
    case QEvent::Timer:
    case QEvent::MetaCall:
        editStep.emplace(nullptr);
        break;
    case QEvent::MouseButtonPress:
    case QEvent::MouseButtonRelease:
    case QEvent::MouseButtonDblClick:
    case QEvent::KeyPress:
    case QEvent::KeyRelease:
    case QEvent::Wheel:
    case QEvent::ContextMenu:
    case QEvent::FocusOut:
        if (ViewProvider *vp = editOfReceiver(receiver))
            editStep.emplace(vp);
        break;
    default:
        break;
    }
    // A sub window's style changed -- a style sheet or a style applied,
    // from anywhere, the Python console's QApplication.setStyleSheet() too --
    // is shown normal and maximized again by Qt, and the keyboard goes along
    // the tab chain and back on the way: out of the view worked in and into
    // the next cell of a split view, which would make that the active view
    // (register 661)
    std::optional<ViewArea::FocusHold> keepFocus;
    if (event->type() == QEvent::StyleChange && qobject_cast<QMdiSubWindow*>(receiver))
        keepFocus.emplace();
    // Where a step it opens is listed (docs/MultiViewEdit.md sec 12.2 rule 4)
    std::optional<InputDocumentScope> input;
    switch (event->type()) {
    case QEvent::MouseButtonPress:
    case QEvent::MouseButtonRelease:
    case QEvent::MouseButtonDblClick:
    case QEvent::KeyPress:
    case QEvent::KeyRelease:
    case QEvent::Wheel:
    case QEvent::ContextMenu:
    case QEvent::Shortcut:
    case QEvent::ShortcutOverride:
    case QEvent::Drop:
        input.emplace(receiver);
        break;
    default:
        break;
    }
    std::optional<InputViewScope> moveView;
    if (event->type() == QEvent::MouseMove)
        moveView.emplace(receiver);
    try {
#if defined(_MSC_VER)
        return guardedDispatch(this, receiver, event);
#else
        return dispatchEvent(receiver, event);
#endif
    }
    catch (const Base::AccessViolation &e) {
        // Fatal: the process survived, but only because the fault was turned
        // into an exception. Whatever it corrupted is still corrupted.
        logNotifyException(Base::CrashLog::Severity::Fatal, "Base::AccessViolation", &e, e.what(), receiver, event);
        warnUnstable(QObject::tr("Access violation"), QString::fromUtf8(e.what()));
    }
    catch (const Base::AbnormalProgramTermination &e) {
        // Fatal too: an abort -- a pure virtual call, a failed check -- turned
        // into this exception by the signal handler. It was logged as caught
        // and nothing told the user, who went on in a session that no longer
        // drew its highlight (docs/HandsOnQueue.md entries 186, 187).
        logNotifyException(Base::CrashLog::Severity::Fatal, "Base::AbnormalProgramTermination", &e, e.what(), receiver, event);
        warnUnstable(QObject::tr("Program error"), QString::fromUtf8(e.what()));
    } catch (const Base::SystemExitException &e) {
        // Not a leak -- this is how a Python sys.exit() reaches the event loop.
        exitWith(e);
        return true;
    }
    catch (const Base::Exception& e) {
        // typeid, not getTypeId(): a Base::ValueError logged itself as
        // "Base::Exception", because the exception classes do not all register
        // a distinct type with the Base type system. typeid gives the dynamic
        // type either way -- readable on MSVC, mangled but unambiguous on gcc.
        logNotifyException(Base::CrashLog::Severity::Caught, typeid(e).name(), &e, e.what(), receiver, event);
        e.ReportException();
        Base::Console().Error("Unhandled Base::Exception caught in GUIApplication::notify\n");
    }
    catch (Py::Exception &) {
        Base::PyGILStateLocker lock;
        Base::PyException e;
        logNotifyException(Base::CrashLog::Severity::Caught, "Py::Exception", &e, e.what(), receiver, event);
        e.ReportException();
        Base::Console().Error("Unhandled Python exception caught in GUIApplication::notify\n");
    }
    catch (const std::exception& e) {
        logNotifyException(Base::CrashLog::Severity::Caught, "std::exception", nullptr, e.what(), receiver, event);
        Base::Console().Error("Unhandled std::exception caught in GUIApplication::notify.\n"
                              "The error message is: %s\n", e.what());
#ifdef FC_DEBUG
        assert(0);
#endif
    }
    catch (...) {
        // Nothing to ask for a message, so the event type below is all the
        // context there is -- which is exactly why it is worth recording.
        logNotifyException(Base::CrashLog::Severity::Caught, "unknown exception", nullptr, "", receiver, event);
        Base::Console().Error("Unhandled unknown exception caught in GUIApplication::notify.\n");
#ifdef FC_DEBUG
        assert(0);
#endif
    }

    // Print some more information to the log file (if active) to ease bug fixing
    try {
        std::stringstream dump;
        dump << "The event type " << (int)event->type() << " was sent to "
             << receiver->metaObject()->className() << "\n";
        dump << "Object tree:\n";
        if (receiver->isWidgetType()) {
            QWidget* w = qobject_cast<QWidget*>(receiver);
            while (w) {
                dump << "\t";
                dump << w->metaObject()->className();
                QString name = w->objectName();
                if (!name.isEmpty())
                    dump << " (" << (const char*)name.toUtf8() << ")";
                w = w->parentWidget();
                if (w)
                    dump << " is child of\n";
            }
            std::string str = dump.str();
            Base::Console().Log("%s",str.c_str());
        }
    }
    catch (...) {
        Base::Console().Log("Invalid recipient and/or event in GUIApplication::notify\n");
    }

    return true;
}

void GUIApplication::commitData(QSessionManager &manager)
{
    if (manager.allowsInteraction()) {
        if (!Gui::getMainWindow()->close()) {
            // cancel the shutdown
            manager.release();
            manager.cancel();
        }
    }
    else {
        // no user interaction allowed, thus close all documents and
        // the main window
        App::GetApplication().closeAllDocuments();
        Gui::getMainWindow()->close();
    }
}

bool GUIApplication::event(QEvent * ev)
{
    if (ev->type() == QEvent::FileOpen) {
        QString file = static_cast<QFileOpenEvent*>(ev)->file();
        QFileInfo fi(file);
        const QString suffix = fi.suffix().toLower();
        if (suffix == QStringLiteral("fcstd") || suffix == QStringLiteral("tstd")) {
            QByteArray fn = file.toUtf8();
            Application::Instance->open(fn, "FreeCAD");
            return true;
        }
    }

    return GUIApplicationNativeEventAware::event(ev);
}

// ----------------------------------------------------------------------------

class GUISingleApplication::Private {
public:
    explicit Private(GUISingleApplication *q_ptr)
      : q_ptr(q_ptr)
      , timer(new QTimer(q_ptr))
    {
        timer->setSingleShot(true);
        std::string exeName = App::Application::getExecutableName();
        serverName = QString::fromStdString(exeName);
    }

    ~Private()
    {
        if (server)
            server->close();
        delete server;
    }

    void setupConnection()
    {
        QLocalSocket socket;
        socket.connectToServer(serverName);
        if (socket.waitForConnected(1000)) {
            this->running = true;
        }
        else {
            startServer();
        }
    }

    void startServer()
    {
        // Start a QLocalServer to listen for connections
        server = new QLocalServer();
        QObject::connect(server, &QLocalServer::newConnection,
                         q_ptr, &GUISingleApplication::receiveConnection);
        // first attempt
        if (!server->listen(serverName)) {
            if (server->serverError() == QAbstractSocket::AddressInUseError) {
                // second attempt
                server->removeServer(serverName);
                server->listen(serverName);
            }
        }
        if (server->isListening()) {
            Base::Console().Log("Local server '%s' started\n", qPrintable(serverName));
        }
        else {
            Base::Console().Log("Local server '%s' failed to start\n", qPrintable(serverName));
        }
    }

    GUISingleApplication *q_ptr;
    QTimer *timer;
    QLocalServer *server{nullptr};
    QString serverName;
    QList<QByteArray> messages;
    bool running{false};
};

GUISingleApplication::GUISingleApplication(int & argc, char ** argv)
    : GUIApplication(argc, argv),
      d_ptr(new Private(this))
{
    d_ptr->setupConnection();
    connect(d_ptr->timer, &QTimer::timeout, this, &GUISingleApplication::processMessages);
}

GUISingleApplication::~GUISingleApplication() = default;

bool GUISingleApplication::isRunning() const
{
    return d_ptr->running;
}

bool GUISingleApplication::sendMessage(const QByteArray &message, int timeout)
{
    QLocalSocket socket;
    bool connected = false;
    for(int i = 0; i < 2; i++) {
        socket.connectToServer(d_ptr->serverName);
        connected = socket.waitForConnected(timeout/2);
        if (connected || i > 0)
            break;
        int ms = 250;
#if defined(Q_OS_WIN)
        Sleep(DWORD(ms));
#else
        usleep(ms*1000);
#endif
    }
    if (!connected)
        return false;

    QDataStream ds(&socket);
    ds << message;
    socket.waitForBytesWritten(timeout);
    return true;
}

void GUISingleApplication::receiveConnection()
{
    QLocalSocket *socket = d_ptr->server->nextPendingConnection();
    if (!socket)
        return;

    connect(socket, &QLocalSocket::disconnected,
            socket, &QLocalSocket::deleteLater);
    if (socket->waitForReadyRead()) {
        QDataStream in(socket);
        if (!in.atEnd()) {
            d_ptr->timer->stop();
            QByteArray message;
            in >> message;
            Base::Console().Log("Received message: %s\n", message.constData());
            d_ptr->messages.push_back(message);
            d_ptr->timer->start(1000);
        }
    }

    socket->disconnectFromServer();
}

void GUISingleApplication::processMessages()
{
    QList<QByteArray> msg = d_ptr->messages;
    d_ptr->messages.clear();
    Q_EMIT messageReceived(msg);
}

// ----------------------------------------------------------------------------

WheelEventFilter::WheelEventFilter(QObject* parent)
  : QObject(parent)
{
}

bool WheelEventFilter::eventFilter(QObject* obj, QEvent* ev)
{
    if (qobject_cast<QComboBox*>(obj) && ev->type() == QEvent::Wheel)
        return true;
    auto sb = qobject_cast<QAbstractSpinBox*>(obj);
    if (sb) {
        if (ev->type() == QEvent::Show) {
            sb->setFocusPolicy(Qt::StrongFocus);
        }
        else if (ev->type() == QEvent::Wheel) {
            return !sb->hasFocus();
        }
    }
    return false;
}

#include "moc_GuiApplication.cpp"
