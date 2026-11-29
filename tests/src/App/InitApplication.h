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
        // In the home the temp guard made for this executable
        // (tests/src/TempGuard.cpp, FC_TEST_OWN_HOME), so that no test
        // writes the account's own profile -- the sandbox's runtime is still
        // the one installed under the account's own data folder, named here:
        // FCX_PYODIDE_USER moves the runtime and its packages together
        // (App/ExpressionPyodide.cpp). A runtime the caller named is kept.
        const char* own = std::getenv("FC_TEST_OWN_HOME");
        const char* named = std::getenv("FCX_PYODIDE_USER");
        if (own && *own && !(named && *named)) {
            const std::string data = App::Application::defaultUserAppDataDir();
            std::error_code ec;
#ifdef _WIN32
            const std::filesystem::path real =
                std::filesystem::path(Base::FileInfo(data).toStdWString()) / "Pyodide";
            if (std::filesystem::is_directory(real, ec)) {
                _wputenv_s(L"FCX_PYODIDE_USER", real.wstring().c_str());
            }
#else
            const std::filesystem::path real = std::filesystem::path(data) / "Pyodide";
            if (std::filesystem::is_directory(real, ec)) {
                ::setenv("FCX_PYODIDE_USER", real.string().c_str(), 1);
            }
#endif
        }
        App::Application::init(argc, const_cast<char**>(argv.data()));  // NOLINT
    }
}

}  // namespace tests

#endif  // TEST_APPLICATION_H
