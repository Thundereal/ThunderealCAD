# SPDX-License-Identifier: LGPL-2.1-or-later
"""A bound on the memory of this process, for tests that read damaged data.

Register 1369. A count out of a damaged file made room for as many items as it said. A
test of that takes all the memory of the computer it runs on where the program is wrong,
and stops whatever else is running there. So it asks for a bound first: the process gets
no more than the bound beyond what it has, and the test fails instead.
"""

import ctypes
import mmap
import sys
import unittest

GIGABYTE = 1 << 30


class NoBound(unittest.SkipTest):
    """The system gives this process no bound, and why. A test that has asked for one
    is skipped with that reason: it is never run without it"""


class _Windows:
    """A job object with this process alone in it. It cannot be left again, but its
    limit is taken off"""

    _job = None

    class _Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", ctypes.c_uint32),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.c_uint32),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.c_uint32),
            ("SchedulingClass", ctypes.c_uint32),
        ]

    class _Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32)] + [
            (name, ctypes.c_size_t)
            for name in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
            )
        ]

    PROCESS_MEMORY = 0x100
    EXTENDED = 9

    def __init__(self):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
        self.kernel.GetCurrentProcess.restype = ctypes.c_void_p

        class Extended(ctypes.Structure):
            _fields_ = [
                ("Basic", self._Basic),
                ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self.extended = Extended

    def _counters(self):
        info = self._Counters()
        info.cb = ctypes.sizeof(info)
        me = ctypes.c_void_p(self.kernel.GetCurrentProcess())
        if not self.kernel.K32GetProcessMemoryInfo(me, ctypes.byref(info), info.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return info

    def used(self):
        return self._counters().PagefileUsage

    def peak(self):
        return self._counters().PeakPagefileUsage

    def limit(self, size):
        if _Windows._job is None:
            job = ctypes.c_void_p(self.kernel.CreateJobObjectW(None, None))
            me = ctypes.c_void_p(self.kernel.GetCurrentProcess())
            if not job or not self.kernel.AssignProcessToJobObject(job, me):
                raise ctypes.WinError(ctypes.get_last_error())
            _Windows._job = job
        info = self.extended()
        if size:
            info.Basic.LimitFlags = self.PROCESS_MEMORY
            info.ProcessMemoryLimit = size
        done = self.kernel.SetInformationJobObject(
            _Windows._job, self.EXTENDED, ctypes.byref(info), ctypes.sizeof(info)
        )
        if not done:
            raise ctypes.WinError(ctypes.get_last_error())

    def holds(self, _more):
        """limit() raises where the system does not take it"""
        return True


class _Posix:
    """The address space, which is what an allocation takes"""

    def __init__(self):
        import resource

        self.resource = resource
        self.had = resource.getrlimit(resource.RLIMIT_AS)

    def _mapped(self):
        """The address space of this process on macOS: hundreds of gigabytes, most of
        it the system's. No limit below it can be set there; one above it is kept"""
        info = (ctypes.c_uint32 * 12)()
        count = ctypes.c_uint32(len(info))
        system = ctypes.CDLL(None)
        me = ctypes.c_uint32.in_dll(system, "mach_task_self_")
        if system.task_info(me, 20, info, ctypes.byref(count)):  # MACH_TASK_BASIC_INFO
            raise OSError("the size of this process cannot be asked for")
        return ctypes.cast(info, ctypes.POINTER(ctypes.c_uint64))[0]

    def used(self):
        if sys.platform == "darwin":
            return self._mapped()
        try:
            with open("/proc/self/statm", encoding="ascii") as told:
                return int(told.read().split()[0]) * self.resource.getpagesize()
        except OSError:
            return self.peak()

    def peak(self):
        try:
            with open("/proc/self/status", encoding="ascii") as told:
                for line in told:
                    if line.startswith("VmPeak"):
                        return int(line.split()[1]) * 1024
        except OSError:
            pass
        size = self.resource.getrusage(self.resource.RUSAGE_SELF).ru_maxrss
        return size if sys.platform == "darwin" else size * 1024

    def limit(self, size):
        soft, hard = self.had
        if size:
            soft = size if hard == self.resource.RLIM_INFINITY else min(size, hard)
        self.resource.setrlimit(self.resource.RLIMIT_AS, (soft, hard))

    def holds(self, more):
        """Whether more than the bound is refused: asked for, and never touched"""
        try:
            mmap.mmap(-1, more + GIGABYTE).close()
        except (OSError, MemoryError):
            return True
        return False


class MemoryBound:
    """No more than `more` bytes beyond what the process has, until release().

    The process itself must be able to ask for that, and the system to keep to it, or
    this raises NoBound: a test that needs the bound is skipped, not run without it.
    """

    def __init__(self, more=4 * GIGABYTE):
        try:
            self._system = _Windows() if sys.platform == "win32" else _Posix()
            self._system.limit(self._system.used() + more)
        except (AttributeError, ImportError, OSError, ValueError) as why:
            raise NoBound("no bound on the memory of this process: %s" % why) from why
        if not self._system.holds(more):
            self._system.limit(0)
            raise NoBound("a bound on the memory of this process is not kept to here")
        self._peak = self._system.peak()

    def grown(self):
        """By how much the most the process ever had has gone up since"""
        return self._system.peak() - self._peak

    def release(self):
        self._system.limit(0)
