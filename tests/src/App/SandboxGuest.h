#ifndef TEST_SANDBOX_GUEST_H
#define TEST_SANDBOX_GUEST_H

// Whether the expression sandbox's guest can boot on this box: the one guard
// of the suites that evaluate in it (ExpressionImageHostTest and the six
// fixtures built on it, ExpressionPyodideOfferTest). A build tree with no
// pyodide runtime staged still has a <datadir>/Pyodide folder and the guest
// wheel -- the build writes both -- so "an image file and a stdlib folder"
// held there, every evaluation then answered "ImageUnavailable: expression
// sandbox image is not available", and 69 cases failed instead of skipping
// (dwin, Windows, 2026-12-04). A pyodide guest needs the runtime itself.

#include <filesystem>
#include <string>
#include <system_error>

#include <App/ExpressionImageHost.h>

// The build's staged runtime folder (tests/CMakeLists.txt).
#ifndef FC_TEST_PYODIDE_DIR
#define FC_TEST_PYODIDE_DIR ""
#endif

namespace tests
{

/// Empty when the guest the host resolves is there to boot; else why not,
/// naming the cure -- the text a suite's GTEST_SKIP prints. Call it after
/// tests::initApplication(), which decides which runtime the tests get.
inline std::string sandboxGuestMissing()
{
    namespace fs = std::filesystem;
    auto& host = App::ExpressionSandbox::ImageHost::instance();
    const std::string runtime = host.runtime();
    const auto where = host.location();
    std::error_code ec;
    if (runtime == "pyodide") {
        const bool wasm = fs::is_regular_file(fs::path(where.stdlib) / "pyodide.asm.wasm", ec);
        const bool wheel = fs::is_regular_file(fs::path(where.image), ec);
        if (wasm && wheel) {
            return {};
        }
        return std::string("no pyodide runtime to boot: ")
            + (wasm ? "" : "no pyodide.asm.wasm in " + where.stdlib)
            + (wasm || wheel ? "" : ", ") + (wheel ? "" : "no guest wheel at " + where.image)
            + ". Configure with FREECAD_PYODIDE_DIR=<a pyodide distribution> to stage one "
              "into " FC_TEST_PYODIDE_DIR ", or name one with FCX_PYODIDE (docs/Testing.md)";
    }
    if (fs::is_regular_file(fs::path(where.image), ec)
        && fs::is_directory(fs::path(where.stdlib), ec)) {
        return {};
    }
    return "no sandbox guest for runtime '" + runtime + "' at " + where.image
        + ": set FCX_IMAGE and FCX_STDLIB, or build with FREECAD_EXPR_IMAGE_DIR";
}

}  // namespace tests

#endif  // TEST_SANDBOX_GUEST_H
