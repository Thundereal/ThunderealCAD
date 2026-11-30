// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "CrashWatchdog.h"

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <dbghelp.h>
#include <cstdio>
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
bool hangWalkForTest = false;  // "walk": the symbolised walk never ends

EXCEPTION_POINTERS* volatile faultInfo = nullptr;
volatile DWORD faultThread = 0;
volatile DWORD faultCode = 0;
volatile LONG busy = 0;
volatile LONG recorded = 0;
volatile ULONGLONG crashedAt = 0;  // GetTickCount64 at crashed()
// The log a symbolised walk is writing to, while it runs (walkStarting() to
// walkDone()): if the bound ends the process then, the bounder says so there
wchar_t walkLogPath[1024] = {};
volatile LONG walking = 0;

// "stack cut at N s, raw frames above", appended to the walk's log by the
// bounder before it ends the process. Kernel calls only -- no heap, no CRT
// lock, nothing the faulting thread may hold -- and a failure is ignored.
void noteWalkCut()
{
    if (::InterlockedCompareExchange(&walking, 0, 0) == 0 || walkLogPath[0] == 0) {
        return;
    }
    HANDLE file = ::CreateFileW(walkLogPath, FILE_APPEND_DATA,
                                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) {
        return;
    }
    char line[96];
    const ULONGLONG ms = ::GetTickCount64() - crashedAt;
    const int len = wsprintfA(line, "\nstack cut at %u s, raw frames above\n",
                              static_cast<unsigned>(ms / 1000));
    DWORD written = 0;
    if (len > 0) {
        ::WriteFile(file, line, static_cast<DWORD>(len), &written, nullptr);
    }
    ::FlushFileBuffers(file);
    ::CloseHandle(file);
}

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
            noteWalkCut();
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
    hangWalkForTest = hang && std::strcmp(hang, "walk") == 0;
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
    crashedAt = ::GetTickCount64();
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

void CrashWatchdog::walkStarting(const std::string& logFile)
{
    if (logFile.empty()
        || ::MultiByteToWideChar(CP_UTF8, 0, logFile.c_str(), -1, walkLogPath,
                                 static_cast<int>(sizeof(walkLogPath) / sizeof(walkLogPath[0])))
            == 0) {
        walkLogPath[0] = 0;
    }
    ::InterlockedExchange(&walking, 1);
    if (hangWalkForTest) {
        ::Sleep(INFINITE);
    }
}

void CrashWatchdog::walkDone()
{
    ::InterlockedExchange(&walking, 0);
}

#if defined(_M_X64)
namespace
{

constexpr int MaxRawFrames = 128;

// The return addresses of the frames of ctx, by RtlLookupFunctionEntry and
// RtlVirtualUnwind: the image's own unwind data, nothing loaded or read from
// a file. Under SEH because the stack it reads may be what the fault broke;
// no C++ object here, which __try does not allow beside it. Returns how many.
int unwindFrames(CONTEXT ctx, DWORD64* pcs, DWORD64* bases)
{
    int count = 0;
    __try {
        while (count < MaxRawFrames && ctx.Rip != 0) {
            DWORD64 base = 0;
            PRUNTIME_FUNCTION function = ::RtlLookupFunctionEntry(ctx.Rip, &base, nullptr);
            pcs[count] = ctx.Rip;
            bases[count] = base;
            ++count;
            if (!function) {
                // a leaf: its return address is where the stack points
                ctx.Rip = *reinterpret_cast<const DWORD64*>(ctx.Rsp);
                ctx.Rsp += sizeof(DWORD64);
            }
            else {
                void* handlerData = nullptr;
                DWORD64 establisher = 0;
                ::RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, ctx.Rip, function, &ctx,
                                   &handlerData, &establisher, nullptr);
            }
        }
    }
    __except (EXCEPTION_EXECUTE_HANDLER) {
        // a broken stack: the frames up to it
    }
    return count;
}

}  // namespace

void CrashWatchdog::rawFrames(const void* context, LineSink out, void* user)
{
    CONTEXT ctx;
    if (context) {
        ctx = *static_cast<const CONTEXT*>(context);
    }
    else {
        ::RtlCaptureContext(&ctx);
    }
    DWORD64 pcs[MaxRawFrames];
    DWORD64 bases[MaxRawFrames];
    const int count = unwindFrames(ctx, pcs, bases);

    // The frames first, each written as it is made and with nothing that
    // locks: the image base, not its name
    char line[MAX_PATH + 96];
    out("raw frames (unwind tables, no symbols):\n", user);
    for (int i = 0; i < count; ++i) {
        std::snprintf(line, sizeof line, "#%d  0x%016llx  0x%016llx+0x%llx\n", i,
                      static_cast<unsigned long long>(pcs[i]),
                      static_cast<unsigned long long>(bases[i]),
                      static_cast<unsigned long long>(bases[i] ? pcs[i] - bases[i] : 0));
        out(line, user);
    }
    // Then which module each base is. GetModuleFileName takes the loader
    // lock, which a fault may have left held: the frames are out by now.
    out("raw frames' modules:\n", user);
    for (int i = 0; i < count; ++i) {
        bool seen = bases[i] == 0;
        for (int j = 0; j < i && !seen; ++j) {
            seen = bases[j] == bases[i];
        }
        if (seen) {
            continue;
        }
        char path[MAX_PATH] = {};
        if (!::GetModuleFileNameA(reinterpret_cast<HMODULE>(bases[i]), path, MAX_PATH)) {
            std::strcpy(path, "?");
        }
        const char* slash = std::strrchr(path, '\\');
        std::snprintf(line, sizeof line, "  0x%016llx  %s\n",
                      static_cast<unsigned long long>(bases[i]), slash ? slash + 1 : path);
        out(line, user);
    }
}
#else
void CrashWatchdog::rawFrames(const void*, LineSink, void*)
{}
#endif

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

void CrashWatchdog::walkStarting(const std::string&)
{}

void CrashWatchdog::walkDone()
{}

void CrashWatchdog::rawFrames(const void*, LineSink, void*)
{}

#endif
