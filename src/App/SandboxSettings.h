// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_SANDBOXSETTINGS_H
#define APP_SANDBOXSETTINGS_H

#include <string>

#include "SandboxParams.h"

namespace App
{

/** The sandbox's string preferences as the main thread read them, for the
 * thread that boots the sandbox (WorkerPool's boot, under its
 * ParameterWorkerScope).
 *
 * SandboxParams' getters hand out a member the main thread assigns when a
 * preference changes. A scalar read off that thread is a benign race; a
 * std::string copied there while the main thread assigns it is not --
 * param-getter-report saw the boot thread read five of them (2026-11-30).
 * So the main thread reads them before the boot starts (read()), and the
 * boot thread puts that copy in force for itself (SandboxSettingsScope):
 * the sites that read them (runtimeChoice(), Pyodide::layout(), the Pyodide
 * runtime's resolve()) take the copy where one stands and the getter
 * everywhere else, the main thread's own reads included.
 */
struct SandboxSettings
{
    std::string runtime;
    std::string pyodideDir;
    std::string pyodideWheel;
    std::string pyodideUserDir;
    std::string pyodidePackages;

    /// The preferences now, through the getters: call it on the main thread
    static SandboxSettings read()
    {
        return {SandboxParams::getRuntime(),
                SandboxParams::getPyodideDir(),
                SandboxParams::getPyodideWheel(),
                SandboxParams::getPyodideUserDir(),
                SandboxParams::getPyodidePackages()};
    }

    /// The copy a SandboxSettingsScope puts in force on this thread, or null
    static const SandboxSettings*& current()
    {
        static thread_local const SandboxSettings* settings = nullptr;
        return settings;
    }

    /// Each preference: this thread's copy if it has one, the getter's else
    static std::string getRuntime()
    {
        return current() ? current()->runtime : SandboxParams::getRuntime();
    }
    static std::string getPyodideDir()
    {
        return current() ? current()->pyodideDir : SandboxParams::getPyodideDir();
    }
    static std::string getPyodideWheel()
    {
        return current() ? current()->pyodideWheel : SandboxParams::getPyodideWheel();
    }
    static std::string getPyodideUserDir()
    {
        return current() ? current()->pyodideUserDir : SandboxParams::getPyodideUserDir();
    }
    static std::string getPyodidePackages()
    {
        return current() ? current()->pyodidePackages : SandboxParams::getPyodidePackages();
    }
};

/// Puts \a settings in force on this thread for as long as it stands
class SandboxSettingsScope
{
public:
    explicit SandboxSettingsScope(const SandboxSettings& settings)
        : previous(SandboxSettings::current())
    {
        SandboxSettings::current() = &settings;
    }
    ~SandboxSettingsScope()
    {
        SandboxSettings::current() = previous;
    }
    SandboxSettingsScope(const SandboxSettingsScope&) = delete;
    SandboxSettingsScope& operator=(const SandboxSettingsScope&) = delete;

private:
    const SandboxSettings* previous;
};

}  // namespace App

#endif  // APP_SANDBOXSETTINGS_H
