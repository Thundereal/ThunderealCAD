// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "CrashWatchdog.h"

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <dbghelp.h>
#include <cstdlib>
#include <cstring>
#endif

using namespace Base;

#if defined(_WIN32)

namespace
{

// The bounds. H is the POSIX half's alarm(10) (crash-handler-alarm): what a
// handler may take after its dump before the process is ended. D is what the
// dump itself may take: MiniDumpNormal is written in well under a second, and
// a dump that stalls must not hold the handler's own bound back for good.
constexpr DWORD DumpBoundMs = 20000;
constexpr DWORD HandlerBoundMs = 10000;
// E: what an exit after a crash may take once the transaction logs are
// flushed (they have a limit of their own, 60 s, and are not cut short).
constexpr DWORD ExitBoundMs = 10000;

using MiniDumpWriteDumpFn = BOOL(WINAPI*)(HANDLE, DWORD, HANDLE, MINIDUMP_TYPE,
                                          PMINIDUMP_EXCEPTION_INFORMATION,
                                          PMINIDUMP_USER_STREAM_INFORMATION,
                                          PMINIDUMP_CALLBACK_INFORMATION);

// All of it set up by start(), and only read or stored to at crash time.
MiniDumpWriteDumpFn writeDump = nullptr;
wchar_t dumpPath[1024] = {};
// Auto reset, one per thread, both set by crashed()
HANDLE dumpEvent = nullptr;
HANDLE boundEvent = nullptr;
HANDLE dumpDoneEvent = nullptr;
HANDLE handlerDoneEvent = nullptr;
HANDLE exitEvent = nullptr;  // auto reset, set by exiting()
// FC_CRASH_TEST_HANG: "1" hangs the handler after the dump, "exit" hangs the
// exit after the bound is armed (CrashExit.py)
bool hangForTest = false;
bool hangExitForTest = false;

EXCEPTION_POINTERS* volatile faultInfo = nullptr;
volatile DWORD faultThread = 0;
volatile DWORD faultCode = 0;
volatile LONG busy = 0;
volatile LONG recorded = 0;

DWORD WINAPI dumper(void*)
{
    for (;;) {
        ::WaitForSingleObject(dumpEvent, INFINITE);
        HANDLE file = ::CreateFileW(dumpPath, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                                    FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file != INVALID_HANDLE_VALUE) {
            MINIDUMP_EXCEPTION_INFORMATION info;
            info.ThreadId = faultThread;
            info.ExceptionPointers = faultInfo;
            // FALSE: the pointers are in this process, not a debuggee's
            info.ClientPointers = FALSE;
            if (writeDump) {
                writeDump(::GetCurrentProcess(), ::GetCurrentProcessId(), file, MiniDumpNormal,
                          faultInfo ? &info : nullptr, nullptr, nullptr);
            }
            ::CloseHandle(file);
        }
        ::SetEvent(dumpDoneEvent);
    }
}

DWORD WINAPI bounder(void*)
{
    const HANDLE events[] = {boundEvent, exitEvent};
    for (;;) {
        if (::WaitForMultipleObjects(2, events, FALSE, INFINITE) == WAIT_OBJECT_0 + 1) {
            // An exit after a crash: whatever it still does, it has E
            ::Sleep(ExitBoundMs);
            ::TerminateProcess(::GetCurrentProcess(), faultCode);
        }
        if (::WaitForSingleObject(handlerDoneEvent, DumpBoundMs + HandlerBoundMs)
            == WAIT_TIMEOUT) {
            ::TerminateProcess(::GetCurrentProcess(), faultCode);
        }
        // survived: ready for the next one
        ::InterlockedExchange(&busy, 0);
    }
}

HANDLE startThread(LPTHREAD_START_ROUTINE routine)
{
    // A small stack, reserved rather than committed: the threads only wait,
    // and the dumper's one call is dbghelp's
    return ::CreateThread(nullptr, 256 * 1024, routine, nullptr,
                          STACK_SIZE_PARAM_IS_A_RESERVATION, nullptr);
}

}  // namespace

void CrashWatchdog::start(const std::string& dumpFile)
{
    if (dumpEvent) {
        return;
    }
    const char* hang = std::getenv("FC_CRASH_TEST_HANG");
    hangForTest = hang && std::strcmp(hang, "1") == 0;
    hangExitForTest = hang && std::strcmp(hang, "exit") == 0;
    if (::MultiByteToWideChar(CP_UTF8, 0, dumpFile.c_str(), -1, dumpPath,
                              static_cast<int>(sizeof(dumpPath) / sizeof(dumpPath[0])))
        == 0) {
        dumpPath[0] = 0;
    }
    // dbghelp now, not at crash time: loading a library takes the loader lock
    if (HMODULE dbghelp = ::LoadLibraryW(L"dbghelp.dll")) {
        writeDump = reinterpret_cast<MiniDumpWriteDumpFn>(
            ::GetProcAddress(dbghelp, "MiniDumpWriteDump"));
    }
    dumpEvent = ::CreateEventW(nullptr, FALSE, FALSE, nullptr);
    boundEvent = ::CreateEventW(nullptr, FALSE, FALSE, nullptr);
    dumpDoneEvent = ::CreateEventW(nullptr, FALSE, FALSE, nullptr);
    handlerDoneEvent = ::CreateEventW(nullptr, FALSE, FALSE, nullptr);
    exitEvent = ::CreateEventW(nullptr, FALSE, FALSE, nullptr);
    if (!dumpEvent || !boundEvent || !dumpDoneEvent || !handlerDoneEvent || !exitEvent) {
        dumpEvent = nullptr;
        return;
    }
    HANDLE one = startThread(dumper);
    HANDLE two = startThread(bounder);
    // The threads are never joined: they wait until the process ends, and
    // ExitProcess ends them with it, on every exit path
    if (one) {
        ::CloseHandle(one);
    }
    if (two) {
        ::CloseHandle(two);
    }
    if (!one || !two) {
        // no watchdog then: crashed() must not wait for a dump nobody writes
        dumpEvent = nullptr;
    }
}

void CrashWatchdog::crashed(void* exceptionPointers, unsigned long code)
{
    ::InterlockedExchange(&recorded, 1);
    if (!dumpEvent) {
        return;
    }
    // A crash while one is handled (another thread's, or the handler's own):
    // the first one's deadline already stands
    if (::InterlockedCompareExchange(&busy, 1, 0) != 0) {
        return;
    }
    faultInfo = static_cast<EXCEPTION_POINTERS*>(exceptionPointers);
    faultThread = ::GetCurrentThreadId();
    faultCode = code;
    ::ResetEvent(handlerDoneEvent);
    ::ResetEvent(dumpDoneEvent);
    ::SetEvent(dumpEvent);
    ::SetEvent(boundEvent);
    ::WaitForSingleObject(dumpDoneEvent, DumpBoundMs);
    if (hangForTest) {
        ::Sleep(INFINITE);
    }
}

void CrashWatchdog::handlerDone()
{
    if (handlerDoneEvent && ::InterlockedCompareExchange(&busy, 1, 1) == 1) {
        ::SetEvent(handlerDoneEvent);
    }
}

bool CrashWatchdog::crashRecorded()
{
    return ::InterlockedCompareExchange(&recorded, 0, 0) != 0;
}

void CrashWatchdog::exiting()
{
    if (!dumpEvent || !crashRecorded()) {
        return;  // a clean exit is never bounded
    }
    ::SetEvent(exitEvent);
    if (hangExitForTest) {
        ::Sleep(INFINITE);
    }
}

bool CrashWatchdog::writesTheDump()
{
    return dumpEvent != nullptr && writeDump != nullptr;
}

#else  // not Windows

void CrashWatchdog::start(const std::string&)
{}

void CrashWatchdog::crashed(void*, unsigned long)
{}

void CrashWatchdog::handlerDone()
{}

bool CrashWatchdog::crashRecorded()
{
    return false;
}

void CrashWatchdog::exiting()
{}

bool CrashWatchdog::writesTheDump()
{
    return false;
}

#endif
