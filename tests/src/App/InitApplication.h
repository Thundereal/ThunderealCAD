#ifndef TEST_APPLICATION_H
#define TEST_APPLICATION_H

#include <array>
#include <cstdlib>
#include <filesystem>
#include <system_error>
#include <App/Application.h>
#include <Base/FileInfo.h>

// The program's own name (tests/CMakeLists.txt passes it as the executables
// get it, src/Main/CMakeLists.txt). A test must start the Application as the
// program does, or it looks for what the program installed per user -- the
// pyodide runtime under <user data>/Pyodide, say -- in another folder: with
// "FreeCAD" hard-coded here, a Thundereal build put its runtime under
// Thundereal\ and the sandbox suites found none ("expression sandbox image is
// not available").
#ifndef FREECAD_APP_NAME
#define FREECAD_APP_NAME "FreeCAD"
#endif

// The build's staged sandbox runtime, <build>/<datadir>/Pyodide
// (tests/CMakeLists.txt); empty, the tests have none of their own.
#ifndef FC_TEST_PYODIDE_DIR
#define FC_TEST_PYODIDE_DIR ""
#endif

namespace tests
{

static void initApplication()
{
    if (App::Application::GetARGC() == 0) {
        constexpr int argc = 1;
        std::array<const char*, argc> argv {FREECAD_APP_NAME};
        App::Application::Config()["ExeName"] = FREECAD_APP_NAME;
        App::Application::Config()["ExeVendor"] = FREECAD_APP_NAME;
        App::Application::Config()["AppDataSkipVendor"] = "true";
        // The sandbox's runtime, never the account's own (2026-12-04): a
        // test that installs a package writes into the user folder it is
        // given, and the account's data folder is the user's profile. In
        // order: a runtime the caller named (FCX_PYODIDE_USER) is kept;
        // else the one the build staged (<build>/<datadir>/Pyodide, what
        // FREECAD_PYODIDE_DIR mirrors there) boots, its user folder -- the
        // packages, the `current` marker -- in the home the temp guard made
        // for this executable (tests/src/TempGuard.cpp, FC_TEST_OWN_HOME) or
        // the one a wrapper gave; else there is none, and the sandbox suites
        // skip, saying how to stage one (tests/src/App/SandboxGuest.h).
        // App::Application::defaultUserAppDataDir() is not asked; that the
        // folder resolved is not under it is a test of its own
        // (ExpressionPyodideTest.theUserFolderIsNotTheAccounts).
        const char* named = std::getenv("FCX_PYODIDE_USER");
        const char* home = std::getenv("FREECAD_USER_HOME");
        const std::filesystem::path staged(FC_TEST_PYODIDE_DIR);
        std::error_code ec;
        if (!(named && *named) && home && *home && !staged.empty()
            && std::filesystem::is_regular_file(staged / "pyodide.asm.wasm", ec)) {
            const std::filesystem::path user = std::filesystem::path(home) / "Pyodide";
            const char* chosen = std::getenv("FCX_PYODIDE");
#ifdef _WIN32
            if (!(chosen && *chosen)) {
                _wputenv_s(L"FCX_PYODIDE", staged.wstring().c_str());
            }
            _wputenv_s(L"FCX_PYODIDE_USER", user.wstring().c_str());
#else
            if (!(chosen && *chosen)) {
                ::setenv("FCX_PYODIDE", staged.string().c_str(), 1);
            }
            ::setenv("FCX_PYODIDE_USER", user.string().c_str(), 1);
#endif
        }
        App::Application::init(argc, const_cast<char**>(argv.data()));  // NOLINT
    }
}

}  // namespace tests

#endif  // TEST_APPLICATION_H
