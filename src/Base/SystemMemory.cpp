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
#include <cstdio>
#include <cstring>
#endif

#if defined(__APPLE__)
#include <libproc.h>
#include <mach/mach.h>
#include <sys/resource.h>
#include <sys/sysctl.h>
#elif defined(_WIN32)
#include <windows.h>
#include <psapi.h>
#else
#include <unistd.h>
#endif

#include "SystemMemory.h"

namespace
{

#if !defined(__APPLE__) && !defined(_WIN32)
/// The number a file holds, false where it holds none ("max", or no file)
bool readNumber(const std::string& path, std::size_t& value)
{
    std::FILE* f = std::fopen(path.c_str(), "r");
    if (!f) {
        return false;
    }
    const bool found = std::fscanf(f, "%zu", &value) == 1;
    std::fclose(f);
    return found;
}

/// The value of a line "<name> <number>", 0 for none
std::size_t readField(const std::string& path, const char* name)
{
    std::size_t value = 0;
    if (std::FILE* f = std::fopen(path.c_str(), "r")) {
        char line[128];
        char key[64];
        std::size_t read = 0;
        while (std::fgets(line, sizeof(line), f)) {
            if (std::sscanf(line, "%63s %zu", key, &read) == 2 && std::strcmp(key, name) == 0) {
                value = read;
                break;
            }
        }
        std::fclose(f);
    }
    return value;
}

/// The groups this process is in, as they stand now
Base::GroupMemory ownGroups()
{
    // A process can be moved to another group, but nothing moves this one
    static const std::string group = [] {
        std::string path;
        if (std::FILE* f = std::fopen("/proc/self/cgroup", "r")) {
            char line[4096];
            while (std::fgets(line, sizeof(line), f)) {
                if (std::strncmp(line, "0::", 3) == 0) {
                    path = line + 3;
                    path.erase(path.find_last_not_of("\r\n") + 1);
                }
            }
            std::fclose(f);
        }
        return path;
    }();
    return Base::groupMemory("/sys/fs/cgroup", group);
}
#endif

}  // namespace

Base::GroupMemory Base::groupMemory(const std::string& root, const std::string& group)
{
    GroupMemory result;
#if !defined(__APPLE__) && !defined(_WIN32)
    // Above the root of a namespace of its own: not to be read from here
    if (group.empty() || group[0] != '/' || group.find("/..") != std::string::npos) {
        return result;
    }
    std::string path = group;
    for (;;) {
        while (!path.empty() && path.back() == '/') {
            path.pop_back();
        }
        const std::string dir = root + path;
        std::size_t used = 0;
        if (readNumber(dir + "/memory.current", used)) {
            // Pages of files not in use go first, without a write mostly
            used -= std::min(used, readField(dir + "/memory.stat", "inactive_file"));
            for (const char* name : {"/memory.max", "/memory.high"}) {
                std::size_t limit = 0;
                if (!readNumber(dir + name, limit)) {
                    continue;
                }
                const std::size_t left = limit > used ? limit - used : 0;
                result.limit = result.bounded ? std::min(result.limit, limit) : limit;
                result.available = result.bounded ? std::min(result.available, left) : left;
                result.bounded = true;
            }
        }
        if (path.empty()) {
            break;
        }
        path.erase(path.rfind('/'));
    }
#else
    (void)root;
    (void)group;
#endif
    return result;
}

std::size_t Base::processMemory(long pid)
{
#if defined(_WIN32)
    std::size_t bytes = 0;
    if (HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE,
                                     static_cast<DWORD>(pid))) {
        PROCESS_MEMORY_COUNTERS_EX counters {};
        if (GetProcessMemoryInfo(process,
                                 reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&counters),
                                 sizeof(counters))) {
            bytes = static_cast<std::size_t>(counters.PrivateUsage);
        }
        CloseHandle(process);
    }
    return bytes;
#elif defined(__APPLE__)
    rusage_info_current info {};
    if (proc_pid_rusage(static_cast<int>(pid), RUSAGE_INFO_CURRENT,
                        reinterpret_cast<rusage_info_t*>(&info))
        != 0) {
        return 0;
    }
    return static_cast<std::size_t>(info.ri_phys_footprint);
#else
    const std::string status = "/proc/" + std::to_string(pid) + "/status";
    return (readField(status, "RssAnon:") + readField(status, "VmSwap:")) * 1024;
#endif
}

int Base::memoryPressure()
{
#if defined(_WIN32)
    static HANDLE low = CreateMemoryResourceNotification(LowMemoryResourceNotification);
    BOOL state = FALSE;
    if (low && QueryMemoryResourceNotification(low, &state) && state) {
        return 2;
    }
    return 0;
#elif defined(__APPLE__)
    int level = 0;
    size_t len = sizeof(level);
    if (sysctlbyname("kern.memorystatus_vm_pressure_level", &level, &len, nullptr, 0) != 0) {
        return 0;
    }
    return level >= 4 ? 2 : level >= 2 ? 1 : 0;
#else
    int level = 0;
    if (std::FILE* f = std::fopen("/proc/pressure/memory", "r")) {
        char line[160];
        while (std::fgets(line, sizeof(line), f)) {
            double avg10 = 0;
            if (std::sscanf(line, "full avg10=%lf", &avg10) == 1 && avg10 >= 10.0) {
                level = std::max(level, 2);
            }
            else if (std::sscanf(line, "some avg10=%lf", &avg10) == 1 && avg10 >= 10.0) {
                level = std::max(level, 1);
            }
        }
        std::fclose(f);
    }
    return level;
#endif
}

std::size_t Base::totalMemory()
{
#if defined(_WIN32)
    MEMORYSTATUSEX status;
    status.dwLength = sizeof(status);
    if (GlobalMemoryStatusEx(&status)) {
        return static_cast<std::size_t>(status.ullTotalPhys);
    }
    return 0;
#elif defined(__APPLE__)
    int64_t bytes = 0;
    size_t len = sizeof(bytes);
    if (sysctlbyname("hw.memsize", &bytes, &len, nullptr, 0) == 0 && bytes > 0) {
        return static_cast<std::size_t>(bytes);
    }
    return 0;
#else
    const long pages = sysconf(_SC_PHYS_PAGES);
    const long size = sysconf(_SC_PAGE_SIZE);
    if (pages <= 0 || size <= 0) {
        return 0;
    }
    const std::size_t all = static_cast<std::size_t>(pages) * static_cast<std::size_t>(size);
    const GroupMemory groups = ownGroups();
    return groups.bounded ? std::min(all, groups.limit) : all;
#endif
}

std::size_t Base::availableMemory()
{
#if defined(_WIN32)
    MEMORYSTATUSEX status;
    status.dwLength = sizeof(status);
    if (GlobalMemoryStatusEx(&status)) {
        return static_cast<std::size_t>(status.ullAvailPhys);
    }
    return 0;
#elif defined(__APPLE__)
    // Free, and what the kernel gives up without writing it out first
    // Asked for once: each call takes a reference to the port
    static const mach_port_t host = mach_host_self();
    vm_size_t page = 0;
    vm_statistics64_data_t vm {};
    mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    if (host_page_size(host, &page) != KERN_SUCCESS
        || host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&vm), &count)
            != KERN_SUCCESS) {
        return 0;
    }
    return static_cast<std::size_t>(vm.free_count + vm.inactive_count + vm.purgeable_count)
        * static_cast<std::size_t>(page);
#else
    if (std::FILE* f = std::fopen("/proc/meminfo", "r")) {
        char line[128];
        std::size_t kb = 0;
        while (std::fgets(line, sizeof(line), f)) {
            if (std::sscanf(line, "MemAvailable: %zu kB", &kb) == 1) {
                break;
            }
            kb = 0;
        }
        std::fclose(f);
        if (kb) {
            // Never 0, which says "not known": a group with nothing left is
            const GroupMemory groups = ownGroups();
            return groups.bounded
                ? std::max<std::size_t>(1, std::min(kb * 1024, groups.available))
                : kb * 1024;
        }
    }
    return 0;
#endif
}
