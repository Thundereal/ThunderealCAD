// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_CRASHWATCHDOG_H
#define BASE_CRASHWATCHDOG_H

#include <string>

#include <FCGlobal.h>

namespace Base
{

/** What bounds a crash on Windows: the dump first, then a deadline.
 *
 * A crash handler allocates and takes the loader lock -- the log entry, the
 * symbolised stack through dbghelp -- and a fault raised with one of those
 * held deadlocks it; nothing used to end such a process (the POSIX half,
 * alarm(10) in the signal handler, is crash-handler-alarm's). Two threads made
 * at start, blocked on events until a crash:
 *
 *  - the dumper writes <UserAppData>crash.dmp from a stack of its own, not
 *    the faulting one, and before anything of the handler's that can stall;
 *  - the bounder ends the process (TerminateProcess, the crash's own code)
 *    if the handler has not finished within the dump's and the handler's
 *    bounds.
 *
 * A handler's first act is crashed(): plain stores and SetEvent, nothing that
 * allocates or locks. It returns once the dump is written. A handler whose
 * process goes on -- the SIGSEGV arm throws, and the GUI may survive it --
 * calls handlerDone() before it throws.
 *
 * Elsewhere than Windows every call does nothing.
 */
class BaseExport CrashWatchdog
{
public:
    /// Makes the two threads; \a dumpFile is where crash.dmp goes (UTF-8).
    /// Reads FC_CRASH_TEST_HANG once (CrashExit.py). Called once, by
    /// App::Application::init.
    static void start(const std::string& dumpFile);

    /// A handler's first act. \a exceptionPointers is the EXCEPTION_POINTERS
    /// of the fault if there is one (nullptr for abort()); \a code is what
    /// the process ends with if the bounder has to end it. Returns when the
    /// dump is written, or after the dump's bound. A second crash while one
    /// is handled returns at once.
    static void crashed(void* exceptionPointers, unsigned long code);

    /// The handler finished and the process goes on.
    static void handlerDone();

    /// Whether a crash has been handled in this process, survived or not:
    /// its interpreter and its state are not to be trusted at exit.
    static bool crashRecorded();

    /// The process ends after a crash (Application::destruct, once the
    /// transaction logs are flushed): what it still does is given 10 s, then
    /// it is ended with the crash's code. Nothing after a clean run.
    static void exiting();

    /// Whether the dump is the watchdog's (it was started): a handler that
    /// used to write its own leaves it to the dumper.
    static bool writesTheDump();
    using LineSink = void (*)(const char* line, void* user);
    /// The frames of \a context (a CONTEXT*, the fault's; nullptr for the
    /// caller's own), from the unwind tables alone -- no dbghelp, no symbol
    /// file read -- each line given to \a out as it is made: "#n  0x<pc>
    /// 0x<image base>+0x<offset>" for every frame, then the module of each
    /// base. A handler writes these before its symbolised stack, which loads
    /// symbols and is what the bound cuts short when that is slow (a DLP hook
    /// scanning each file read: 368 module loads and not one frame in 27 s,
    /// 2026-11-30). The names come last because GetModuleFileName takes the
    /// loader lock. x64 only; elsewhere nothing is given.
    static void rawFrames(const void* context, LineSink out, void* user);
    /// A handler's symbolised walk starts, writing to \a logFile (UTF-8; ""
    /// when it cannot tell). If the bound ends the process before
    /// walkDone(), the bounder appends "stack cut at N s, raw frames above"
    /// there first, so a cut log does not read as a whole one; a walk that
    /// finishes is ended by the handler's own "stack complete".
    /// FC_CRASH_TEST_HANG=walk makes the walk never end (CrashExit.py).
    static void walkStarting(const std::string& logFile);
    /// The symbolised walk finished.
    static void walkDone();
};

}  // namespace Base

#endif  // BASE_CRASHWATCHDOG_H
