// SPDX-License-Identifier: LGPL-2.1-or-later

// The temp guard of the C++ tests: FC_TEST_TEMP_GUARD set to "report" gives the
// process a temporary folder of its own -- fc-guard-<pid>-<token> in the one it
// was given, TMPDIR (TEMP and TMP on Windows) and FREECAD_USER_TEMP pointed there
// before any test runs -- and lists what is left in it when the tests are
// done; "fail" also fails the run naming it. An empty folder is removed. Unset,
// nothing is changed. A folder per process because ctest runs each test as a
// process of its own, several at a time: a shared folder would put one test's
// leftovers on another's account. Made new, never found: Windows hands a pid
// out again inside one ctest run, and a folder named by the pid alone was
// then an earlier process's, its leftovers reported by the later one (g1pro,
// 2026-11-29: one file reported by four tests).
//
// And, in every executable whatever FC_TEST_TEMP_GUARD says, the account's own
// profile is left alone (2026-11-30). Every executable that started the
// Application read and wrote the default user.cfg and system.cfg -- g1pro
// measured ctest -R ^Document moving %APPDATA%\Thundereal\user.cfg -- and the
// sandbox's audit log and the Material folder went to the default user data:
//   - with no FREECAD_USER_HOME given, the process gets a home of its own,
//     fc-home-<pid>-<token> in the temporary folder it was given, removed at
//     the end; FC_TEST_OWN_HOME says so, and tests::initApplication() then
//     names the sandbox runtime of the account's own data folder
//     (FCX_PYODIDE_USER), so the sandbox suites still find it. A home a
//     wrapper gave is used as it is;
//   - the default user.cfg and system.cfg (as the program finds them with
//     no variable set) are read at the start and again at the end, and a
//     difference fails the executable aloud. FC_TEST_PROFILE_DIR points the
//     check at another folder, for the check's own test.

#include "gtest/gtest.h"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <random>
#include <string>
#include <system_error>
#include <vector>

#include <fstream>
#include <iterator>
#include <optional>
#include <utility>

#ifdef _WIN32
#include <process.h>
#include <stdlib.h>
#include <shlobj.h>
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")
#else
#include <pwd.h>
#include <unistd.h>
#endif

#ifndef FREECAD_APP_NAME
#define FREECAD_APP_NAME "FreeCAD"
#endif

namespace
{

namespace fs = std::filesystem;

void setVariable(const char* name, const std::string& value)
{
#ifdef _WIN32
    _putenv_s(name, value.c_str());
#else
    ::setenv(name, value.c_str(), 1);
#endif
}

void unsetVariable(const char* name)
{
#ifdef _WIN32
    _putenv_s(name, "");
#else
    ::unsetenv(name);
#endif
}

/// The folder of the default user.cfg and system.cfg: what the program uses
/// with no FREECAD_USER_* variable set (App/Application.cpp, ExtractUserPath)
fs::path defaultProfileDir()
{
    if (const char* given = std::getenv("FC_TEST_PROFILE_DIR"); given && *given) {
        return fs::path(given);
    }
    const std::string name = FREECAD_APP_NAME;
#if defined(_WIN32)
    PWSTR roaming = nullptr;
    fs::path dir;
    if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_RoamingAppData, 0, nullptr, &roaming))) {
        dir = fs::path(roaming) / name;
    }
    CoTaskMemFree(roaming);
    return dir;
#else
    // the account's home, as Qt and Foundation find it: not HOME
    const passwd* account = getpwuid(getuid());
    const fs::path home = account && account->pw_dir ? fs::path(account->pw_dir) : fs::path();
#if defined(__APPLE__)
    return home.empty() ? home : home / "Library" / "Preferences" / name;
#else
    const char* xdg = std::getenv("XDG_CONFIG_HOME");
    if (xdg && *xdg) {
        return fs::path(xdg) / name;
    }
    return home.empty() ? home : home / ".config" / name;
#endif
#endif
}

std::optional<std::string> contentOf(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return std::nullopt;
    }
    return std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
}

class TempGuard: public ::testing::Environment
{
public:
    void SetUp() override
    {
        // A death test's child (gtest runs the executable again for it, the
        // "threadsafe" style) is in its parent's folders already: ones of its
        // own would put what it writes where the parent does not look
        // (NotifyFault reads the child's crash log), and it ends without a
        // TearDown to report or remove them
        if (!GTEST_FLAG_GET(internal_run_death_test).empty()) {
            return;
        }
        const fs::path profile = defaultProfileDir();
        if (!profile.empty()) {
            for (const char* file : {"user.cfg", "system.cfg"}) {
                m_profile.emplace_back(profile / file, contentOf(profile / file));
            }
        }
        std::error_code ec;
        const fs::path base = fs::temp_directory_path(ec);
        if (ec) {
            return;
        }
        // KEEP ALIKE with App/Application.cpp's initConfig, which gives a
        // Python suite run (-t) the same home: the name fc-home-... in the
        // temporary folder, FREECAD_USER_HOME, FC_TEST_OWN_HOME=1 (register 320)
        const char* given = std::getenv("FREECAD_USER_HOME");
        if (!given || !*given) {
            m_home = madeFolder(base, "fc-home-");
            if (!m_home.empty()) {
                setVariable("FREECAD_USER_HOME", m_home.string());
                setVariable("FC_TEST_OWN_HOME", "1");
                // one of the caller's would win over the home
                unsetVariable("FREECAD_USER_DATA");
            }
        }
        const char* mode = std::getenv("FC_TEST_TEMP_GUARD");
        if (!mode || !*mode) {
            return;
        }
        m_mode = mode;
        m_dir = madeFolder(base, "fc-guard-");
        if (m_dir.empty()) {
            return;
        }
        const std::string dir = m_dir.string();
#ifdef _WIN32
        setVariable("TEMP", dir);
        setVariable("TMP", dir);
#else
        setVariable("TMPDIR", dir);
#endif
        setVariable("FREECAD_USER_TEMP", dir);
    }

    void TearDown() override
    {
        std::error_code ec;
        if (!m_home.empty()) {
            fs::remove_all(m_home, ec);
            ec.clear();
        }
        for (const auto& [path, before] : m_profile) {
            if (contentOf(path) != before) {
                std::cerr << "PROFILE GUARD: the tests wrote the account's own " << path.string()
                          << "\n";
                ADD_FAILURE() << "the tests wrote the account's own profile: " << path.string();
            }
        }
        if (m_dir.empty()) {
            return;
        }
        std::vector<std::string> left;
        for (const auto& entry : fs::directory_iterator(m_dir, ec)) {
            left.push_back(entry.path().filename().string());
        }
        if (left.empty()) {
            fs::remove(m_dir, ec);
            return;
        }
        // the tests that ran: under ctest, one (a process each)
        const auto* unit = ::testing::UnitTest::GetInstance();
        std::string ran;
        int count = 0;
        for (int i = 0; i < unit->total_test_suite_count(); ++i) {
            const auto* suite = unit->GetTestSuite(i);
            for (int j = 0; j < suite->total_test_count(); ++j) {
                const auto* info = suite->GetTestInfo(j);
                if (!info->should_run()) {
                    continue;
                }
                if (++count <= 3) {
                    ran +=
                        std::string(ran.empty() ? "" : ", ") + suite->name() + "." + info->name();
                }
            }
        }
        if (count > 3) {
            ran += " and " + std::to_string(count - 3) + " more";
        }
        std::cerr << "TEMP GUARD (" << m_mode << "): " << left.size() << " left in "
                  << m_dir.string() << " by " << ran << "\n";
        for (const auto& name : left) {
            std::cerr << "TEMP GUARD left: " << name << "\n";
        }
        if (m_mode == "fail") {
            ADD_FAILURE() << "the tests left " << left.size() << " entries in " << m_dir.string();
        }
    }

private:
    /// A folder `prefix`<pid>-<token> in `base`, made by this call
    static fs::path madeFolder(const fs::path& base, const std::string& prefix)
    {
        // Short: a deep temporary root plus a long name passed MAX_PATH for
        // the transaction log's paths on Windows, and ten of its cases
        // miscounted (g1pro, 2026-11-29). Four hex digits are enough, a
        // name being taken only when this call made it
        std::error_code ec;
        std::random_device random;
        for (int tries = 0; tries < 64; ++tries) {
            char token[8];
            std::snprintf(token, sizeof(token), "%04x", unsigned(random() & 0xffffu));
            const fs::path dir = base / (prefix + std::to_string(int(getpid())) + "-" + token);
            // true only for one this call made: one already there is not ours
            if (fs::create_directory(dir, ec) && !ec) {
                return dir;
            }
        }
        return {};
    }

    std::string m_mode;
    fs::path m_dir;
    fs::path m_home;
    std::vector<std::pair<fs::path, std::optional<std::string>>> m_profile;
};

[[maybe_unused]] const auto* const registered = ::testing::AddGlobalTestEnvironment(new TempGuard);

}  // namespace
