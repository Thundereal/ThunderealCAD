# run-on-hidden-desktop.ps1 <command line> [-Desktop current]
#
# Runs `cmd /c <command line>` on a desktop of its own (WinSta0\fcad-gui-test,
# or GT_DESKTOP_NAME), waits for it and exits with its exit code. A GUI test run
# this way has real
# windows -- OpenGL and Direct3D work, unlike QT_QPA_PLATFORM=offscreen, where
# on Windows a QOpenGLWidget is "not supported on this platform", the 3D view
# never draws and every saveRenderDump times out -- and none of it shows on
# the user's screen. Nothing there takes input: QTest events still reach the
# widgets, the system pointer and SetCursorPos do not. Nor is anything there
# composed: a screen read (QScreen::grabWindow, BitBlt, PrintWindow) returns
# the pixels of the desktop on display, the user's -- a widget's grab() and
# saveRenderDump are what reads a window here. A box left open is
# unseen as well: the test's own sweeper and the guard's timeout end it
# (scripts/gui-test-guard.py).
#
# -Desktop current: the same, on the desktop this runs on (gui-test.cmd's
# GT_DESKTOP=screen and offscreen).
#
# The test runs in a job object, and nothing it started outlives it. The
# guard ends FreeCAD at the test's timeout, but not what FreeCAD started: a
# browser driver's node (and the Chrome it drives) went on running, orphaned,
# after the test was over -- on a box running hundreds of tests, browsers and
# node processes piling up (dwin, 2026-11-30). So:
#   - when the command ends, whatever is still in its job is ended, and said;
#   - past GT_TIMEOUT + 60 s -- the guard ends FreeCAD at GT_TIMEOUT, its
#     second chance at +30 -- the whole tree is ended, FreeCAD too (one whose
#     Python is stuck cannot end itself), and the exit code is 124;
#   - if this script itself is ended, the job goes with its handle
#     (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE).
# Only what the command started is in the job: it is assigned before the
# command's first instruction runs (created suspended), and nothing else ever
# is.
#
# Used by scripts/gui-test.cmd, the Windows GUI test driver.
#
# The child inherits this process's environment and current directory; the
# command line does its own redirection (cmd /c "... > log 2>&1").
param([Parameter(Mandatory = $true)][string]$CommandLine,
      [string]$Desktop = 'hidden')

$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public static class HiddenDesktop
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO
    {
        public int cb;
        public string lpReserved;
        public string lpDesktop;
        public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute;
        public int dwFlags;
        public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_INFORMATION
    {
        public IntPtr hProcess, hThread;
        public int dwProcessId, dwThreadId;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct JOBOBJECT_BASIC_LIMIT_INFORMATION
    {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize;
        public UIntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct IO_COUNTERS
    {
        public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount;
        public ulong ReadTransferCount, WriteTransferCount, OtherTransferCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
        public IO_COUNTERS IoInfo;
        public UIntPtr ProcessMemoryLimit;
        public UIntPtr JobMemoryLimit;
        public UIntPtr PeakProcessMemoryUsed;
        public UIntPtr PeakJobMemoryUsed;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateDesktop(string name, IntPtr device, IntPtr devmode, int flags,
                                       uint access, IntPtr attributes);

    [DllImport("user32.dll", SetLastError = true)]
    static extern bool CloseDesktop(IntPtr desktop);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcess(string app, System.Text.StringBuilder cmd, IntPtr pa, IntPtr ta,
                                     bool inherit, uint flags, IntPtr env, string dir,
                                     ref STARTUPINFO si, out PROCESS_INFORMATION pi);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateJobObject(IntPtr attributes, string name);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetInformationJobObject(IntPtr job, int infoClass,
                                               ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION info,
                                               int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool QueryInformationJobObject(IntPtr job, int infoClass, IntPtr info, int size,
                                                 IntPtr returned);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool TerminateJobObject(IntPtr job, uint code);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern uint ResumeThread(IntPtr thread);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool TerminateProcess(IntPtr process, uint code);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern uint WaitForSingleObject(IntPtr handle, uint ms);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetExitCodeProcess(IntPtr process, out uint code);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);

    const uint GENERIC_ALL = 0x10000000;
    const uint CREATE_NO_WINDOW = 0x08000000;
    const uint CREATE_SUSPENDED = 0x00000004;
    const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;
    const int JobObjectBasicProcessIdList = 3;
    const int JobObjectExtendedLimitInformation = 9;
    const uint WAIT_TIMEOUT = 0x102;

    /// The processes still in the job: id and name, the job's console host
    /// left out of the names (it goes when its last client does).
    static List<string> Left(IntPtr job)
    {
        var left = new List<string>();
        int size = 8 + IntPtr.Size * 1024;
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try {
            if (!QueryInformationJobObject(job, JobObjectBasicProcessIdList, buffer, size, IntPtr.Zero))
                return left;
            int count = Marshal.ReadInt32(buffer, 4);
            for (int i = 0; i < count; ++i) {
                long pid = Marshal.ReadIntPtr(buffer, 8 + i * IntPtr.Size).ToInt64();
                string name;
                try {
                    var process = System.Diagnostics.Process.GetProcessById((int)pid);
                    if (process.HasExited)
                        continue;
                    name = process.ProcessName;
                }
                catch (Exception) {
                    // gone already: the job lists a process until it is
                    // fully torn down, and one on its way out is not left
                    continue;
                }
                if (!string.Equals(name, "conhost", StringComparison.OrdinalIgnoreCase))
                    left.Add(name + " " + pid);
            }
        }
        finally {
            Marshal.FreeHGlobal(buffer);
        }
        return left;
    }

    public static int Run(string desktopName, string commandLine, int timeoutSeconds)
    {
        // PowerShell passes its $null to a string parameter as "": either means the
        // desktop this runs on
        if (string.IsNullOrEmpty(desktopName))
            desktopName = null;
        IntPtr desktop = IntPtr.Zero;
        if (desktopName != null) {
            desktop = CreateDesktop(desktopName, IntPtr.Zero, IntPtr.Zero, 0, GENERIC_ALL, IntPtr.Zero);
            if (desktop == IntPtr.Zero)
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), "CreateDesktop");
        }
        IntPtr job = CreateJobObject(IntPtr.Zero, null);
        if (job == IntPtr.Zero)
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), "CreateJobObject");
        try {
            var limits = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            if (!SetInformationJobObject(job, JobObjectExtendedLimitInformation, ref limits,
                                         Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION))))
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), "SetInformationJobObject");

            var si = new STARTUPINFO();
            si.cb = Marshal.SizeOf(typeof(STARTUPINFO));
            si.lpDesktop = desktopName != null ? "WinSta0\\" + desktopName : null;
            PROCESS_INFORMATION pi;
            var cmd = new System.Text.StringBuilder(
                Environment.ExpandEnvironmentVariables("%ComSpec%") + " /c \"" + commandLine + "\"");
            if (!CreateProcess(null, cmd, IntPtr.Zero, IntPtr.Zero, false,
                               CREATE_NO_WINDOW | CREATE_SUSPENDED,
                               IntPtr.Zero, null, ref si, out pi))
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), "CreateProcess");
            if (!AssignProcessToJobObject(job, pi.hProcess)) {
                int error = Marshal.GetLastWin32Error();
                TerminateProcess(pi.hProcess, 1);
                throw new System.ComponentModel.Win32Exception(error, "AssignProcessToJobObject");
            }
            ResumeThread(pi.hThread);

            uint deadline = timeoutSeconds > 0 ? (uint)(timeoutSeconds + 60) * 1000 : 0xFFFFFFFF;
            uint code;
            if (WaitForSingleObject(pi.hProcess, deadline) == WAIT_TIMEOUT) {
                List<string> all = Left(job);
                Console.Error.WriteLine("gui-test: no end after " + (timeoutSeconds + 60)
                                        + " s: ending the test's processes: " + string.Join(", ", all));
                TerminateJobObject(job, 124);
                WaitForSingleObject(pi.hProcess, 30000);
                code = 124;
            }
            else {
                GetExitCodeProcess(pi.hProcess, out code);
                List<string> left = Left(job);
                if (left.Count > 0)
                    Console.Error.WriteLine("gui-test: ending what the test left running: "
                                            + string.Join(", ", left));
                TerminateJobObject(job, 1);
            }
            CloseHandle(pi.hThread);
            CloseHandle(pi.hProcess);
            return (int)code;
        }
        finally {
            CloseHandle(job);
            if (desktop != IntPtr.Zero)
                CloseDesktop(desktop);
        }
    }
}
'@

# GT_DESKTOP_NAME: a desktop of another name, for runs side by side that must
# not take each other's focus (scripts/gui-test-suite.py gives each worker one)
$name = if ($Desktop -eq 'current') { $null } elseif ($env:GT_DESKTOP_NAME) { $env:GT_DESKTOP_NAME } else { 'fcad-gui-test' }
$timeout = 0
if ($env:GT_TIMEOUT) { [void][int]::TryParse($env:GT_TIMEOUT, [ref]$timeout) }
$code = [HiddenDesktop]::Run($name, $CommandLine, $timeout)
exit $code
