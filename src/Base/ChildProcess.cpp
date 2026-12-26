/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei <realthunder.dev@gmail.com>             *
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
#include <algorithm>
#include <memory>
#include <vector>
#endif

#include <QProcess>

#ifdef FC_OS_WIN32
#include <windows.h>
#endif

#include "ChildProcess.h"

void Base::inheritOnlyOwnHandles(QProcess& process)
{
#ifdef FC_OS_WIN32
    process.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments* args) {
        // What CreateProcess reads through the pointer handed it: kept until
        // the next start on this thread, by which time that call is long
        // done (the modifier runs right before it, on the starting thread).
        struct Extended
        {
            STARTUPINFOEXW info {};
            std::vector<char> list;
            std::vector<HANDLE> handles;
            ~Extended()
            {
                if (info.lpAttributeList) {
                    DeleteProcThreadAttributeList(info.lpAttributeList);
                }
            }
        };
        static thread_local std::unique_ptr<Extended> slot;
        slot = std::make_unique<Extended>();
        Extended& x = *slot;

        // The child's standard handles where Qt gave it any -- its pipes, or
        // null for a channel closed -- and only those that can be inherited:
        // the list refuses any other.
        STARTUPINFOW* si = args->startupInfo;
        if (si && (si->dwFlags & STARTF_USESTDHANDLES)) {
            for (HANDLE h : {si->hStdInput, si->hStdOutput, si->hStdError}) {
                DWORD flags = 0;
                if (h && h != INVALID_HANDLE_VALUE && GetHandleInformation(h, &flags)
                    && (flags & HANDLE_FLAG_INHERIT)
                    && std::find(x.handles.begin(), x.handles.end(), h) == x.handles.end()) {
                    x.handles.push_back(h);
                }
            }
        }
        if (x.handles.empty()) {
            // Nothing of its own to inherit: nothing at all.
            args->inheritHandles = FALSE;
            return;
        }
        SIZE_T size = 0;
        InitializeProcThreadAttributeList(nullptr, 1, 0, &size);
        x.list.resize(size);
        auto list = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(x.list.data());
        if (!InitializeProcThreadAttributeList(list, 1, 0, &size)) {
            return;  // started as Qt would have
        }
        x.info.lpAttributeList = list;
        if (!UpdateProcThreadAttribute(list,
                                       0,
                                       PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                       x.handles.data(),
                                       x.handles.size() * sizeof(HANDLE),
                                       nullptr,
                                       nullptr)) {
            return;  // ditto; the list goes with the slot
        }
        x.info.StartupInfo = *si;
        x.info.StartupInfo.cb = sizeof(STARTUPINFOEXW);
        args->startupInfo = &x.info.StartupInfo;
        args->flags |= EXTENDED_STARTUPINFO_PRESENT;
    });
#elif QT_VERSION >= QT_VERSION_CHECK(6, 6, 0)
    QProcess::UnixProcessParameters params;
    params.flags = QProcess::UnixProcessFlag::CloseFileDescriptors;
    process.setUnixProcessParameters(params);
#else
    (void)process;
#endif
}

void Base::endWithThisProgram(const QProcess& process)
{
#ifdef FC_OS_WIN32
    // Never closed by us: the system does when this program ends
    static const HANDLE job = []() -> HANDLE {
        HANDLE made = CreateJobObjectW(nullptr, nullptr);
        if (!made) {
            return nullptr;
        }
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits {};
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if (!SetInformationJobObject(made, JobObjectExtendedLimitInformation, &limits,
                                     sizeof(limits))) {
            CloseHandle(made);
            return nullptr;
        }
        return made;
    }();
    const auto pid = static_cast<DWORD>(process.processId());
    if (!job || !pid) {
        return;
    }
    if (HANDLE child = OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, FALSE, pid)) {
        AssignProcessToJobObject(job, child);
        CloseHandle(child);
    }
#else
    (void)process;
#endif
}
