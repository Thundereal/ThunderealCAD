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
};

}  // namespace Base

#endif  // BASE_CRASHWATCHDOG_H
