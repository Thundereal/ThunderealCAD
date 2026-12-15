// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <limits>
#include <memory>
#include <mutex>
#include <set>
#include <sstream>
#include <thread>

#ifndef _WIN32
# include <csignal>
# include <unistd.h>
#endif
#include <cctype>

#include <QCoreApplication>
#include <QProcess>
#include <QProcessEnvironment>
#include <QString>
#include <QStringList>

#include <App/Application.h>
#include <Base/Console.h>
#include <Base/Parameter.h>

#include "OpenFoamBackend.h"
#include "OpenFoamCase.h"
#include <Base/ChildProcess.h>

using namespace Fluid::Solver;
namespace fs = std::filesystem;

namespace
{
ParameterGrp::handle preferences()
{
    return App::GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/Mod/Fluid");
}

std::string readFile(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    std::ostringstream text;
    text << in.rdbuf();
    return text.str();
}

std::string quoted(const std::string& text)
{
    std::string out = "'";
    for (char c : text) {
        if (c == '\'') {
            out += "'\\''";
        }
        else {
            out += c;
        }
    }
    return out + "'";
}

// A path as the shell the commands run in takes it: on Windows MSYS2's,
// the drive C: as /c; elsewhere as it is. UTF-8, as the command is.
std::string shellPath(const fs::path& path)
{
#ifdef _WIN32
    const std::u8string wide = path.generic_u8string();
    std::string text(wide.begin(), wide.end());
    if (text.size() >= 2 && text[1] == ':') {
        text = "/" + std::string(1, static_cast<char>(std::tolower(text[0]))) + text.substr(2);
    }
    return text;
#else
    return path.string();
#endif
}

#ifdef _WIN32
// What ESI's Windows build runs in: Windows' own variables, MSYS2's tools
// beside its bash, MS-MPI's mpiexec when it is installed, and the user its
// MSYS2 home is made for (its OpenFOAM-MSYS2.bat sets the same).
QProcessEnvironment windowsEnvironment(const std::string& shell)
{
    QProcessEnvironment env;
    const QProcessEnvironment mine = QProcessEnvironment::systemEnvironment();
    for (const char* name : {"SystemRoot",
                             "windir",
                             "SystemDrive",
                             "USERPROFILE",
                             "APPDATA",
                             "LOCALAPPDATA",
                             "TEMP",
                             "TMP",
                             "COMPUTERNAME",
                             "NUMBER_OF_PROCESSORS",
                             "PROCESSOR_ARCHITECTURE",
                             "ProgramFiles",
                             "MSMPI_BIN",
                             "MSMPI_INC",
                             "MSMPI_LIB64"}) {
        const QString key = QString::fromLatin1(name);
        if (mine.contains(key)) {
            env.insert(key, mine.value(key));
        }
    }
    QString path = QString::fromStdWString(fs::path(shell).parent_path().wstring());
    if (mine.contains(QStringLiteral("MSMPI_BIN"))) {
        path += QLatin1Char(';') + mine.value(QStringLiteral("MSMPI_BIN"));
    }
    const QString root = mine.value(QStringLiteral("SystemRoot"), QStringLiteral("C:\\Windows"));
    path += QLatin1Char(';') + root + QStringLiteral("\\System32");
    env.insert(QStringLiteral("PATH"), path);
    env.insert(QStringLiteral("MSYSTEM"), QStringLiteral("MSYS"));
    env.insert(QStringLiteral("CHERE_INVOKING"), QStringLiteral("1"));
    env.insert(QStringLiteral("HOME"), QStringLiteral("/home/ofuser"));
    env.insert(QStringLiteral("USER"), QStringLiteral("ofuser"));
    env.insert(QStringLiteral("USERNAME"), QStringLiteral("ofuser"));
    return env;
}
#endif

// This process's environment without what points programs at its own
// libraries: an OpenFOAM of another prefix must load its own.
QProcessEnvironment cleanEnvironment()
{
    QProcessEnvironment env;
    const QProcessEnvironment mine = QProcessEnvironment::systemEnvironment();
    for (const char* name : {"HOME", "USER", "LOGNAME", "LANG", "TMPDIR", "SHELL"}) {
        if (mine.contains(QString::fromLatin1(name))) {
            env.insert(QString::fromLatin1(name), mine.value(QString::fromLatin1(name)));
        }
    }
    env.insert(QStringLiteral("PATH"), QStringLiteral("/usr/local/bin:/usr/bin:/bin"));
    return env;
}

// A shell command run to its end, or until stop says so: its exit code, -1
// when it could not start, -7 when stopped. The command is the head of a
// process group of its own, and stopping ends the whole group -- mpirun and
// the solvers under it.
int runShell(const std::string& command,
             bool clean,
             const std::string& shell,
             const std::function<bool()>& stop,
             const std::function<void()>& idle,
             std::string* output = nullptr)
{
#ifdef _WIN32
    // ESI's build: its MSYS2 bash, the tree of what it started ended by
    // taskkill when stopped (mpiexec and the solvers under it)
    (void)clean;
    if (shell.empty()) {
        return -1;
    }
    QProcess process;
    process.setProcessEnvironment(windowsEnvironment(shell));
    process.setProcessChannelMode(QProcess::MergedChannels);
    Base::inheritOnlyOwnHandles(process);
    process.start(QString::fromStdWString(fs::path(shell).wstring()),
                  QStringList() << QStringLiteral("-c") << QString::fromStdString(command));
    if (!process.waitForStarted(10000)) {
        return -1;
    }
    const qint64 pid = process.processId();
    while (!process.waitForFinished(200)) {
        if (output) {
            *output += process.readAll().toStdString();
        }
        if (stop && stop()) {
            // taskkill says "SUCCESS: The process with PID ... has been
            // terminated." per process; QProcess::execute() forwarded that
            // to the program's own output (seen on Windows, 2026-12-06), so
            // it goes nowhere. No console window opens for it in the GUI:
            // Qt starts a console program with CREATE_NO_WINDOW when the
            // caller has no console (qprocess_win.cpp, Qt 6.11).
            QProcess killer;
            killer.setStandardOutputFile(QProcess::nullDevice());
            killer.setStandardErrorFile(QProcess::nullDevice());
            Base::inheritOnlyOwnHandles(killer);
            killer.start(QStringLiteral("taskkill"),
                         QStringList() << QStringLiteral("/T") << QStringLiteral("/F")
                                       << QStringLiteral("/PID") << QString::number(pid));
            killer.waitForFinished(10000);
            process.waitForFinished(5000);
            return -7;
        }
        if (idle) {
            idle();
        }
    }
    if (output) {
        *output += process.readAll().toStdString();
    }
    return process.exitStatus() == QProcess::NormalExit ? process.exitCode() : -1;
#else
    QProcess process;
    process.setProcessEnvironment(clean ? cleanEnvironment()
                                        : QProcessEnvironment::systemEnvironment());
    process.setChildProcessModifier([] {
        ::setsid();
    });
    process.setProcessChannelMode(QProcess::MergedChannels);
    Base::inheritOnlyOwnHandles(process);
    process.start(shell.empty() ? QStringLiteral("bash") : QString::fromStdString(shell),
                  QStringList() << QStringLiteral("-c") << QString::fromStdString(command));
    if (!process.waitForStarted(10000)) {
        return -1;
    }
    const auto pid = static_cast<pid_t>(process.processId());
    while (!process.waitForFinished(200)) {
        if (output) {
            *output += process.readAll().toStdString();
        }
        if (stop && stop()) {
            ::kill(-pid, SIGTERM);
            if (!process.waitForFinished(5000)) {
                ::kill(-pid, SIGKILL);
                process.waitForFinished(5000);
            }
            return -7;
        }
        if (idle) {
            idle();
        }
    }
    if (output) {
        *output += process.readAll().toStdString();
    }
    return process.exitStatus() == QProcess::NormalExit ? process.exitCode() : -1;
#endif
}

// How a folder's OpenFOAM is made callable; empty when the folder holds
// none.
std::string preambleOf(const fs::path& place)
{
    std::error_code ec;
#ifdef _WIN32
    // ESI's Windows build: the folder it was installed to, or its OpenFOAM
    // inside the MSYS2 it ships, or that OpenFOAM's etc/bashrc
    const auto bashrcIn = [&](const fs::path& folder) {
        const fs::path home = folder / "msys64" / "home" / "ofuser" / "OpenFOAM";
        std::vector<fs::path> found;
        for (const auto& entry : fs::directory_iterator(home, ec)) {
            if (entry.path().filename().string().rfind("OpenFOAM-", 0) == 0
                && fs::exists(entry.path() / "etc" / "bashrc", ec)) {
                found.push_back(entry.path() / "etc" / "bashrc");
            }
        }
        std::ranges::sort(found, std::greater<>());
        return found.empty() ? fs::path() : found.front();
    };
    fs::path bashrc;
    if (fs::is_regular_file(place, ec)) {
        bashrc = place;
    }
    else if (fs::exists(place / "etc" / "bashrc", ec)) {
        bashrc = place / "etc" / "bashrc";
    }
    else {
        bashrc = bashrcIn(place);
    }
    return bashrc.empty() ? std::string() : "source " + quoted(shellPath(bashrc));
#endif
    if (fs::is_regular_file(place, ec)) {
        return "source " + quoted(place.string());
    }
    // a conda prefix: its activation needs no conda
    const fs::path conda = place / "etc" / "conda" / "activate.d" / "openfoam_activate.sh";
    if (fs::exists(conda, ec)) {
        return "export CONDA_PREFIX=" + quoted(place.string()) + "; export PATH="
            + quoted((place / "bin").string()) + ":$PATH; source " + quoted(conda.string());
    }
    if (fs::exists(place / "etc" / "bashrc", ec)) {
        return "source " + quoted((place / "etc" / "bashrc").string());
    }
    return {};
}

// The bash the OpenFOAM at a place is run by: on Windows the MSYS2 bash of
// ESI's build, in the folder it was installed to above that place; empty
// elsewhere, for the bash on PATH -- and on Windows when there is none.
std::string shellOf(const fs::path& place)
{
#ifdef _WIN32
    std::error_code ec;
    for (fs::path at = fs::absolute(place, ec); !at.empty(); at = at.parent_path()) {
        const fs::path bash = at / "msys64" / "usr" / "bin" / "bash.exe";
        if (fs::exists(bash, ec)) {
            return bash.string();
        }
        if (at == at.parent_path()) {
            break;
        }
    }
    return {};
#else
    (void)place;
    return {};
#endif
}

// Whether that preamble gives an interFoam we can drive; what it is.
bool probe(const std::string& preamble,
           bool clean,
           const std::string& shell,
           OpenFoamInstall& found,
           std::string& whyNot)
{
    std::string out;
    const std::string script =
        (preamble.empty() ? std::string() : preamble + " >/dev/null 2>&1; ")
        + "command -v interFoam >/dev/null 2>&1 || { echo NONE; exit 0; }; "
          "echo \"API ${FOAM_API:-none}\"; "
          "if ldd \"$(command -v interFoam)\" 2>/dev/null | grep -q '/dummy/libPstream'; "
          "then echo SERIAL; else echo PARALLEL; fi"
#ifdef _WIN32
          // MS-MPI's mpiexec is installed apart, and only as administrator
          "; command -v mpiexec >/dev/null 2>&1 || echo NOMPI"
#endif
        ;
    if (runShell(script, clean, shell, nullptr, nullptr, &out) != 0 || out.find("NONE") != std::string::npos
        || out.find("API ") == std::string::npos) {
        whyNot = "no interFoam";
        return false;
    }
    std::istringstream in(out.substr(out.find("API ") + 4));
    std::string api;
    in >> api;
    if (api == "none") {
        // The Foundation's releases have no FOAM_API; their dictionaries
        // differ from what this backend writes
        whyNot = "an OpenFOAM of the Foundation's line; the backend writes for the ESI "
                 "releases (v2012 and later)";
        return false;
    }
    found.found = true;
    found.preamble = preamble;
    found.cleanEnvironment = clean;
    found.shell = shell;
    found.version = api;
    found.parallel =
        out.find("PARALLEL") != std::string::npos && out.find("NOMPI") == std::string::npos;
    return true;
}

// One duct of the check, run in a folder of its own under base: what its
// flow lost, NaN when it did not run.
double ductRun(const std::string& preamble,
               bool clean,
               const std::string& shell,
               const fs::path& base,
               int axis,
               std::string& notStarted)
{
    const double none = std::numeric_limits<double>::quiet_NaN();
    const OpenFoam::Case made = OpenFoam::ductCase(axis);
    const fs::path folder = base / ("duct" + std::to_string(axis));
    try {
        for (const auto& [name, text] : made.files) {
            const fs::path path = folder / name;
            fs::create_directories(path.parent_path());
            std::ofstream out(path, std::ios::binary);
            out << text;
            if (!out) {
                return none;
            }
        }
    }
    catch (const std::exception&) {
        return none;
    }
    for (const auto& step : made.steps) {
        const std::string command = (preamble.empty() ? std::string() : preamble + " >/dev/null 2>&1; ")
            + "cd " + quoted(shellPath(folder)) + " && " + step.command + " > log." + step.name
            + " 2>&1";
        if (runShell(command, clean, shell, nullptr, nullptr) != 0) {
            // a program the system could not load (bash's and MSYS2's
            // words): the install's programs do not start, which is not
            // the same as nothing seen
            std::istringstream log(readFile(folder / ("log." + step.name)));
            for (std::string line; std::getline(log, line);) {
                if (line.find("error while loading shared libraries") != std::string::npos) {
                    line.erase(line.find_last_not_of("\r\n \t") + 1);
                    notStarted = line;
                    break;
                }
            }
            return none;
        }
    }
    return OpenFoam::ductLoss(readFile(folder / "postProcessing" / "pressure" / "0" / "p"));
}

// The verdicts of the check kept from one session to the next, by what
// was tested: the solver's stress library, its size and its date.
fs::path verdictsFile()
{
    return fs::path(App::Application::getUserCachePath()) / "Fluid" / "openfoam-viscous.txt";
}

std::string testedOf(const std::string& preamble, bool clean, const std::string& shell)
{
    std::string out;
    const std::string script = (preamble.empty() ? std::string() : preamble + " >/dev/null 2>&1; ")
        + "lib=$(ldd \"$(command -v simpleFoam)\" 2>/dev/null | "
          "awk '/libincompressibleTurbulenceModels/ {print $3; exit}'); "
          "[ -n \"$lib\" ] && stat -Lc 'TESTED %n %s %Y' \"$lib\"";
    if (runShell(script, clean, shell, nullptr, nullptr, &out) != 0) {
        return {};
    }
    const auto at = out.find("TESTED ");
    if (at == std::string::npos) {
        return {};
    }
    std::string key = out.substr(at + 7);
    key.erase(key.find_last_not_of("\r\n") + 1);
    return key;
}

std::vector<fs::path> globbed(const fs::path& folder, const std::string& prefix)
{
    std::vector<fs::path> found;
    std::error_code ec;
    for (const auto& entry : fs::directory_iterator(folder, ec)) {
        if (entry.path().filename().string().rfind(prefix, 0) == 0) {
            found.push_back(entry.path());
        }
    }
    // the newest release first
    std::ranges::sort(found, std::greater<>());
    return found;
}

OpenFoamInstall search()
{
    OpenFoamInstall install;
#ifdef __APPLE__
    // No OpenFOAM on macOS in this release (ruled 2026-12-05,
    // docs/FluidSimulation.md sec 14.58): nothing is looked for
    install.searched = "OpenFOAM is not supported on macOS in this release, so the studies "
                       "that need it run on Linux and Windows only.";
    return install;
#endif
    std::vector<std::string> looked;
    std::string refused;
    auto attempt = [&](const std::string& where,
                       const std::string& preamble,
                       bool clean,
                       const std::string& shell) {
        std::string whyNot;
        // programs that cannot start for want of Microsoft MPI: refused
        // before anything is run (sec 14.59)
        if (const std::string missing = OpenFoamBackend::mpiMissingAt(where);
            !missing.empty()) {
            if (refused.empty()) {
                refused = "The OpenFOAM at " + where + " is not used: " + missing + ".";
            }
            looked.push_back(where + " (not used)");
            return false;
        }
        if (probe(preamble, clean, shell, install, whyNot)) {
            const std::string fault = OpenFoamBackend::viscousFault(preamble, clean, shell);
            if (fault.empty()) {
                install.where = where;
                install.refused = refused;
                return true;
            }
            // found, and not to be used: the search goes on
            install = OpenFoamInstall {};
            whyNot = "not used";
            if (refused.empty()) {
                refused = "The OpenFOAM at " + where + " is not used: " + fault + ".";
            }
        }
        looked.push_back(where + " (" + whyNot + ")");
        return false;
    };
    const std::string set = preferences()->GetASCII("OpenFoamPath", "");
    if (!set.empty()) {
        const std::string preamble = preambleOf(set);
        if (preamble.empty()) {
            looked.push_back(set + " (the preference OpenFoamPath: no OpenFOAM there)");
        }
        else if (attempt(set, preamble, true, shellOf(set))) {
            return install;
        }
    }
    // the environment's own word for where it is, before its PATH
    if (const char* named = std::getenv("FLUID_OPENFOAM_PATH"); named && *named) {
        const std::string preamble = preambleOf(named);
        if (preamble.empty()) {
            looked.push_back(std::string(named) + " (FLUID_OPENFOAM_PATH: no OpenFOAM there)");
        }
        else if (attempt(named, preamble, true, shellOf(named))) {
            return install;
        }
    }
#ifndef _WIN32
    // on Windows there is no shell of its own to look in
    if (attempt("the environment", "", false, {})) {
        return install;
    }
#endif
    for (const auto& place : OpenFoamBackend::usualPlaces()) {
        const std::string preamble = preambleOf(place);
        if (!preamble.empty() && attempt(place, preamble, true, shellOf(place))) {
            return install;
        }
    }
    std::string text = refused.empty() ? std::string("OpenFOAM was not found. ")
                                       : refused + " No other was found. ";
    text += "Looked in: ";
    for (std::size_t i = 0; i < looked.size(); ++i) {
        text += (i ? "; " : "") + looked[i];
    }
#ifdef _WIN32
    text += "; and where ESI's Windows installer puts it (under %APPDATA% and Program "
            "Files, Keysight\\OpenFOAM and Keysight-OpenCFD\\OpenFOAM).";
    const std::string folder = "the folder it was installed to";
#else
    text += "; and the usual places (" + OpenFoamBackend::downloadFolder()
        + ", /usr/lib/openfoam, /opt, ~/OpenFOAM).";
    const std::string folder = "its folder or its etc/bashrc";
#endif
    // with one found and refused, the preference cannot mend that one: it
    // is offered for another (sec 14.59)
    text += refused.empty()
        ? " Set the preference Mod/Fluid/OpenFoamPath to " + folder + "."
        : " If another OpenFOAM is installed elsewhere, set the preference "
          "Mod/Fluid/OpenFoamPath to " + folder + ".";
    install.searched = text;
    install.refused = refused;
    return install;
}

std::mutex installMutex;
bool installKnown = false;
OpenFoamInstall installFound;

// The last lines of a step's log that say what went wrong.
std::string tailOf(const fs::path& log)
{
    const std::string text = readFile(log);
    const auto fatal = text.find("FOAM FATAL");
    std::string tail = fatal != std::string::npos ? text.substr(fatal)
                                                  : text.substr(text.size() > 600
                                                                    ? text.size() - 600
                                                                    : 0);
    if (tail.size() > 900) {
        tail.resize(900);
    }
    return tail;
}

class OpenFoamSession: public Session
{
public:
    // Made on the main thread, prepared and run on the run's own: the
    // preferences are read here, as the parameter store may not be read
    // from another thread while the main one uses it
    explicit OpenFoamSession(OpenFoamInstall install)
        : install(std::move(install))
        , keepAsked(preferences()->GetBool("KeepCase", false))
        , processesAsked(preferences()->GetInt("Processes", 0))
    {}

    ~OpenFoamSession() override
    {
        if (!folder.empty() && !keep) {
            std::error_code ec;
            fs::remove_all(folder, ec);
        }
    }

    Status prepare(const Model& given, std::string& why) override
    {
        model = given;
        if (!install.found) {
            why = install.searched;
            return Status::NotFound;
        }
        OpenFoam::CaseOptions options;
        options.processes = processesFor(given);
#ifdef _WIN32
        options.launcher = "mpiexec -n";
#endif
        if (!OpenFoam::makeCase(model, options, made, why)) {
            return model.fluids.empty() && !steady() ? Status::Empty : Status::Unsupported;
        }
        keep = keepAsked;
        try {
            const fs::path base = fs::path(App::Application::getTempPath());
            for (int attempt = 0; attempt < 1000 && folder.empty(); ++attempt) {
                const fs::path candidate = base / ("FluidCase_" + std::to_string(QCoreApplication::applicationPid()) + "_"
                                                   + std::to_string(attempt));
                if (fs::create_directory(candidate)) {
                    folder = candidate;
                }
            }
            if (folder.empty()) {
                why = "no folder for the case could be made in " + base.string();
                return Status::Failed;
            }
            for (const auto& [name, text] : made.files) {
                const fs::path path = folder / name;
                fs::create_directories(path.parent_path());
                std::ofstream out(path, std::ios::binary);
                out << text;
                if (!out) {
                    why = "cannot write " + path.string();
                    return Status::Failed;
                }
            }
        }
        catch (const std::exception& e) {
            why = e.what();
            return Status::Failed;
        }
        return Status::Ok;
    }

    Status run(FrameSink& sink, std::string& why) override
    {
        // The frame at the start is the model's own: the volumes as given,
        // or the faces of the fluid's space with no pressure on them yet
        Frame first;
        first.time = 0.0;
        if (steady()) {
            first.points = model.domain.points;
            first.triangles = model.domain.triangles;
            first.values.assign(first.points.size(), 0.0);
            first.openings.resize(model.inlets.size() + model.outlets.size());
            first.wallHeats.assign(model.heatedWalls.size(), 0.0);
            liquidOf(model, liquid);
        }
        for (const auto& fluid : model.fluids) {
            const int offset = static_cast<int>(first.points.size());
            first.points.insert(first.points.end(),
                                fluid.surface.points.begin(),
                                fluid.surface.points.end());
            for (const auto& t : fluid.surface.triangles) {
                first.triangles.push_back({t[0] + offset, t[1] + offset, t[2] + offset});
            }
        }
        sink.frame(first);

        for (const auto& step : made.steps) {
            const std::string command = (install.preamble.empty() ? std::string()
                                                                   : install.preamble + "; ")
                + "cd " + quoted(shellPath(folder)) + " && " + step.command + " > log." + step.name
                + " 2>&1";
            const int code = runShell(
                command,
                install.cleanEnvironment,
                install.shell,
                [&] {
                    return sink.cancelled();
                },
                [&] {
                    if (step.solver) {
                        emit(sink, false);
                    }
                });
            if (code == -7) {
                return Status::Cancelled;
            }
            if (code != 0) {
                keep = true;
                why = step.name + " failed; the case is kept in " + folder.string() + ". "
                    + tailOf(folder / ("log." + step.name));
                return Status::Failed;
            }
            long kept = 0;
            long left = 0;
            if (step.name == "snappyHexMesh"
                && OpenFoam::meshLost(readFile(folder / ("log." + step.name)), kept, left)) {
                // the solver would fail next, saying nothing of why
                keep = true;
                why = "the mesher kept " + std::to_string(left) + " of the fluid's "
                    + std::to_string(kept)
                    + " cells: somewhere the fluid's space is too thin for cells of this size "
                      "-- under three of them across. Use smaller cells. The case is kept in "
                    + folder.string() + ".";
                return Status::Failed;
            }
            if (step.name == "snappyHexMesh" && steady()) {
                const auto lost = OpenFoam::openingsLost(
                    model,
                    readFile(folder / "constant" / "polyMesh" / "boundary"));
                if (!lost.empty()) {
                    // the solver would fail next, naming a patch
                    keep = true;
                    why = "the mesh has no face of ";
                    for (std::size_t i = 0; i < lost.size(); ++i) {
                        why += (i ? ", " : "") + lost[i];
                    }
                    why += ": cells of this size close the way between there and the rest of "
                           "the fluid's space -- somewhere a gap is under two of them across. "
                           "Use smaller cells. The case is kept in "
                        + folder.string() + ".";
                    return Status::Failed;
                }
            }
            if (step.name == "checkMesh" && steady()) {
                // A part of the space the cells cut off from the rest is
                // left out of the mesh and the run goes on without it. The
                // cells of a whole mesh fill the space to its curved
                // walls' flat pieces: 98.7% of it at the least over the
                // tests' cases (docs/FluidSimulation.md sec 14.50)
                const double cells = OpenFoam::meshVolume(readFile(folder / "log.checkMesh"));
                // (the fluid's and the solid parts' together)
                double space = volumeOf(model.domain);
                for (const auto& solid : model.solids) {
                    space += volumeOf(solid.surface);
                }
                if (cells > 0.0 && space > 0.0 && cells < 0.95 * space) {
                    keep = true;
                    why = "the cells fill "
                        + std::to_string(static_cast<int>(std::lround(100.0 * cells / space)))
                        + "% of the fluid's space: cells of this size close the way to a "
                          "part of it -- somewhere a gap is under two of them across -- and "
                          "that part is left out. Use smaller cells. The case is kept in "
                        + folder.string() + ".";
                    return Status::Failed;
                }
            }
            if (step.solver) {
                emit(sink, true);
            }
        }
        return Status::Ok;
    }

private:
    // one fluid filling its space: settling, or through time
    bool steady() const
    {
        return fillsItsSpace(model);
    }
    bool unsteady() const
    {
        return model.analysis == Analysis::Unsteady;
    }

    void emit(FrameSink& sink, bool finished)
    {
        if (steady()) {
            emitResiduals(sink);
            emitProbes(sink, finished);
            emitSkins(sink, finished);
        }
        else {
            emitSamples(sink, finished);
            emitFrames(sink, finished);
        }
    }

    // A steady flow's residuals, a step at a time as the solver's log has
    // them whole: the run's progress towards settling.
    void emitResiduals(FrameSink& sink)
    {
        const OpenFoam::Residuals marks = OpenFoam::residualMarks(model);
        if (marks.fields.empty()) {
            return;
        }
        if (!residualsStarted) {
            sink.residualFields(marks.fields, marks.marks);
            residualsStarted = true;
        }
        std::ifstream in(folder / ("log." + OpenFoam::solverName(model)), std::ios::binary);
        if (!in) {
            return;
        }
        in.seekg(static_cast<std::streamoff>(residualsRead));
        const std::string text {std::istreambuf_iterator<char>(in),
                                std::istreambuf_iterator<char>()};
        std::vector<std::vector<double>> rows;
        residualsRead += OpenFoam::readResiduals(text, marks.fields, rows);
        for (const auto& row : rows) {
            sink.residuals(row[0], std::vector<double>(row.begin() + 1, row.end()));
        }
        // The solver of heat through solid parts does not stop by its
        // residuals (measured: sec 14.55): it is told to write and end at
        // the first step that has them all under their marks
        if (!model.solids.empty() && !stopAsked && !rows.empty()) {
            const auto& last = rows.back();
            bool under = last.size() == marks.marks.size() + 1;
            for (std::size_t k = 0; under && k < marks.marks.size(); ++k) {
                under = last[k + 1] < marks.marks[k];  // (a value not there is under nothing)
            }
            if (under) {
                std::ofstream(folder / OpenFoam::stopFile) << "\n";
                stopAsked = true;
            }
        }
    }

    // Where the solver's tables are: with solid parts each region has a
    // folder of its own, and the fluid's is "fluid".
    // (the values at points are the other way about: the region's folder
    // inside the function's)
    fs::path probes(const char* name) const
    {
        return model.solids.empty() ? folder / "postProcessing" / name / "0"
                                    : folder / "postProcessing" / name / "fluid" / "0";
    }

    fs::path tables() const
    {
        return model.solids.empty() ? folder / "postProcessing"
                                    : folder / "postProcessing" / "fluid";
    }

    // The monitors of a fluid filling its space, a row a step of the
    // solver: the pressures -- the solver's are over the density -- and
    // the forces on the walls asked of, each along its monitor's way. The
    // tables are written together, so their rows go together; the last is
    // left while the solver runs -- it may be half written.
    void emitProbes(FrameSink& sink, bool finished)
    {
        if (model.monitors.empty()) {
            return;
        }
        bool anyPressure = false;
        bool anyTemperature = false;
        for (const auto& monitor : model.monitors) {
            anyPressure = anyPressure || monitor.kind == MonitorKind::Pressure;
            anyTemperature = anyTemperature || monitor.kind == MonitorKind::Temperature;
        }
        std::vector<std::vector<double>> pressures;
        if (anyPressure) {
            pressures = OpenFoam::readTable(
                readFile(probes("pressure") / OpenFoam::shownPressureName(model)));
        }
        std::vector<std::vector<double>> temperatures;
        if (anyTemperature) {
            temperatures =
                OpenFoam::readTable(readFile(probes("temperature") / "T"));
        }
        std::vector<std::vector<std::vector<double>>> forces;
        std::vector<std::vector<std::vector<double>>> moments;
        bool anyTorque = false;
        for (const auto& monitor : model.monitors) {
            anyTorque = anyTorque || monitor.kind == MonitorKind::Torque;
        }
        for (const auto& name : made.forces) {
            forces.push_back(OpenFoam::readTable(
                readFile(folder / "postProcessing" / name / "0" / "force.dat")));
            if (anyTorque) {
                moments.push_back(OpenFoam::readTable(
                    readFile(folder / "postProcessing" / name / "0" / "moment.dat")));
            }
        }
        // the tables are a row a step each: the first there is gives the
        // times, and no more rows are taken than the shortest has
        const auto& timed = anyPressure ? pressures : anyTemperature ? temperatures : forces.front();
        std::size_t rows = timed.size();
        if (anyTemperature) {
            rows = std::min(rows, temperatures.size());
        }
        for (const auto& table : forces) {
            rows = std::min(rows, table.size());
        }
        for (const auto& table : moments) {
            rows = std::min(rows, table.size());
        }
        if (!finished && rows > 0) {
            --rows;
        }
        const std::vector<int> forced = forcedWalls(model);
        const double nan = std::numeric_limits<double>::quiet_NaN();
        for (; sampled < rows; ++sampled) {
            std::vector<double> values;
            std::size_t p = 0;
            std::size_t warm = 0;
            for (const auto& monitor : model.monitors) {
                if (monitor.kind == MonitorKind::Pressure) {
                    const auto& row = pressures[sampled];
                    const std::size_t column = 1 + p++;
                    values.push_back(column < row.size() ? row[column] * liquid.density : nan);
                    continue;
                }
                if (monitor.kind == MonitorKind::Temperature) {
                    const auto& row = temperatures[sampled];
                    const std::size_t column = 1 + warm++;
                    values.push_back(column < row.size() ? row[column] : nan);
                    continue;
                }
                const auto which = static_cast<std::size_t>(
                    std::ranges::find(forced, monitor.wall) - forced.begin());
                if (monitor.kind == MonitorKind::Torque) {
                    values.push_back(which < moments.size()
                                         ? OpenFoam::torqueAbout(forces[which][sampled],
                                                                 moments[which][sampled],
                                                                 monitor.point,
                                                                 monitor.direction)
                                         : nan);
                    continue;
                }
                values.push_back(which < forces.size()
                                     ? OpenFoam::forceAlong(forces[which][sampled],
                                                            monitor.direction)
                                     : nan);
            }
            const double time = timed[sampled].front();
            sink.sample(time, values);
            seen.resize(values.size());
            for (std::size_t j = 0; j < values.size(); ++j) {
                seen[j].push_back(values[j]);
            }
            seenTo = time;
        }
        // Past the model's end the run goes on while a monitor still
        // changes: once none does, the solver is told to write and end
        // -- with too few values to say, it goes on to have them
        if (!finished && !stopAsked && OpenFoam::goesOn(model) && seenTo >= model.timeEnd
            && seen.front().size() >= cycleSamples) {
            std::vector<int> kinds;
            for (const auto& monitor : model.monitors) {
                kinds.push_back(static_cast<int>(monitor.kind));
            }
            const std::vector<double> changes = cycleChanges(seen, kinds);
            if (std::ranges::none_of(changes, [](double change) {
                    return change > cycleReached;
                })) {
                std::ofstream(folder / OpenFoam::stopFile) << "\n";
                stopAsked = true;
            }
        }
    }

    // A steady flow's frames: the pressure on every patch as the solver
    // wrote it at a step, the patches joined, and what each opening's
    // tables have at that step. The latest is left while the solver runs.
    void emitSkins(FrameSink& sink, bool finished)
    {
        std::vector<std::pair<double, fs::path>> times;
        std::error_code ec;
        for (const auto& entry : fs::directory_iterator(folder / "postProcessing" / "skin", ec)) {
            try {
                std::size_t used = 0;
                const std::string name = entry.path().filename().string();
                const double time = std::stod(name, &used);
                if (used == name.size() && !emitted.contains(name)) {
                    times.emplace_back(time, entry.path());
                }
            }
            catch (const std::exception&) {
            }
        }
        std::ranges::sort(times);
        const std::size_t ready = finished ? times.size() : (times.empty() ? 0 : times.size() - 1);
        const std::size_t openings = model.inlets.size() + model.outlets.size();
        // the patches in the case's order, each that has its pressure
        // written: the walls, the openings, what the fluid slides along,
        // the walls a force is asked of and the moving ones
        const std::vector<std::string> patches = OpenFoam::skinPatches(model);
        for (std::size_t i = 0; i < ready; ++i) {
            Frame frame;
            frame.time = times[i].first;
            bool whole = true;
            for (std::size_t k = 0; k < patches.size() && whole; ++k) {
                const std::string& name = patches[k];
                Frame patch;
                whole = OpenFoam::readFieldVtk(readFile(times[i].second / (name + ".vtk")),
                                               OpenFoam::shownPressureName(model),
                                               patch);
                const int offset = static_cast<int>(frame.points.size());
                frame.points.insert(frame.points.end(), patch.points.begin(), patch.points.end());
                for (const auto& t : patch.triangles) {
                    frame.triangles.push_back({t[0] + offset, t[1] + offset, t[2] + offset});
                }
                for (double value : patch.values) {
                    frame.values.push_back(value * liquid.density);
                }
                if (model.heat && whole) {
                    Frame warm;
                    whole = OpenFoam::readFieldVtk(readFile(times[i].second / (name + ".vtk")),
                                                   "T",
                                                   warm)
                        && warm.values.size() == patch.values.size();
                    frame.temperatures.insert(frame.temperatures.end(),
                                              warm.values.begin(),
                                              warm.values.end());
                }
            }
            if (!whole) {
                if (!finished) {
                    return;  // not whole yet: the next look takes it
                }
                continue;
            }
            for (std::size_t k = 0; k < openings; ++k) {
                const std::string name = OpenFoam::openingName(model, k);
                OpeningFlow opening;
                const auto valueAt = [&](const char* what) {
                    const auto table = OpenFoam::readTable(
                        readFile(tables() / (name + what) / "0" / "surfaceFieldValue.dat"));
                    // a steady flow's rows are a step apart; through time
                    // the row is the step the frame was written at, and no
                    // step is longer than the frames are apart
                    const auto* row = OpenFoam::rowAt(
                        table,
                        frame.time,
                        unsteady() ? 0.5 * model.outputInterval : 0.5);
                    return row && row->size() > 1 ? (*row)[1]
                                                  : std::numeric_limits<double>::quiet_NaN();
                };
                opening.pressure = valueAt("P") * liquid.density;
                // the solver counts what leaves the mesh
                opening.flow = k < model.inlets.size() ? -valueAt("Q") : valueAt("Q");
                if (model.heat) {
                    opening.temperature = valueAt("T");
                }
                frame.openings.push_back(opening);
            }
            for (std::size_t k = 0; k < model.heatedWalls.size(); ++k) {
                // the slope summed over the wall, K m, out of the fluid:
                // warmer at the wall is heat given
                // (a solid part's face: in the part's region, the heat
                // into the part, by the part's conductivity)
                const int part = model.heatedWalls[k].solid;
                const bool ofPart =
                    part >= 0 && static_cast<std::size_t>(part) < model.solids.size();
                const auto table = OpenFoam::readTable(readFile(
                    (ofPart ? folder / "postProcessing"
                                  / OpenFoam::solidName(static_cast<std::size_t>(part))
                            : tables())
                    / ("heated" + std::to_string(k) + "H") / "0" / "surfaceFieldValue.dat"));
                const auto* row = OpenFoam::rowAt(table,
                                                  frame.time,
                                                  unsteady() ? 0.5 * model.outputInterval : 0.5);
                // -- and, with the eddies modelled, the slope by their
                // diffusivity at the wall, K m^2/s
                double given = std::numeric_limits<double>::quiet_NaN();
                if (row && row->size() > 1) {
                    given = (*row)[1]
                        * (ofPart ? model.solids[static_cast<std::size_t>(part)].conductivity
                                  : liquid.conductivity);
                    if (model.turbulence != Turbulence::Laminar) {
                        given = row->size() > 2
                            ? given + (*row)[2] * liquid.density * liquid.specificHeat
                            : std::numeric_limits<double>::quiet_NaN();
                    }
                }
                frame.wallHeats.push_back(given);
            }
            if (unsteady()) {
                if (!takeInside(frame, times[i].second.filename().string()) && !finished) {
                    return;  // the cells are not written yet
                }
                takeStep(frame);
                if (finished && i + 1 == ready && model.turbulence != Turbulence::Laminar) {
                    // written once, at the run's end, under its last time
                    OpenFoam::readWallUnits(
                        readFile(folder / "postProcessing" / "yPlus" / "0" / "yPlus.dat"),
                        made.wallAreas,
                        frame.wallUnits);
                }
            }
            else if (finished && i + 1 == ready) {
                takeInside(frame, {});
                OpenFoam::readWallUnits(
                    readFile(folder / "postProcessing" / "yPlus" / "0" / "yPlus.dat"),
                    made.wallAreas,
                    frame.wallUnits);
            }
            sink.frame(frame);
            emitted.insert(times[i].second.filename().string());
        }
    }

    // The fluid inside as the solver left it, for the run's last frame: the
    // function object writes it once, at the end, under the step it ended at.
    // Through time it writes it with every frame: 'time' is then the
    // folder's name, the frame's own.
    bool takeInside(Frame& frame, const std::string& time) const
    {
        std::error_code ec;
        for (const auto& entry : fs::directory_iterator(
                 model.solids.empty() ? folder / "postProcessing" / "inside"
                                      : folder / "postProcessing" / "inside" / "fluid",
                 ec)) {
            if (!time.empty() && entry.path().filename().string() != time) {
                continue;
            }
            Frame inside;
            if (!OpenFoam::readInside(
                    readFile(entry.path()
                             / (std::string(model.heat ? "cells_T_" : "cells_")
                                + OpenFoam::shownPressureName(model) + "_U.xy")),
                    inside,
                    model.heat)) {
                continue;
            }
            frame.heats = std::move(inside.heats);
            frame.centres = std::move(inside.centres);
            frame.velocities = std::move(inside.velocities);
            frame.pressures = std::move(inside.pressures);
            for (double& pressure : frame.pressures) {
                pressure *= liquid.density;
            }
            return true;
        }
        return false;
    }

    // The step the solver was taking at a frame of a flow through time,
    // from its log, and the step cells all of the model's resolution would
    // let it take.
    void takeStep(Frame& frame)
    {
        std::ifstream in(folder / ("log." + OpenFoam::solverName(model)), std::ios::binary);
        in.seekg(static_cast<std::streamoff>(logRead));
        const std::string text {std::istreambuf_iterator<char>(in),
                                std::istreambuf_iterator<char>()};
        logRead += OpenFoam::readSteps(text, lastStep, steps);
        frame.step = OpenFoam::stepAt(steps, frame.time);
        double fastest = 0.0;
        for (const auto& v : frame.velocities) {
            fastest = std::max(fastest, std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]));
        }
        if (frame.step > 0.0 && fastest > 0.0) {
            frame.stepOfEvenCells = std::min(model.resolution / fastest, model.outputInterval);
        }
    }

    // As many processes as the mesh is worth: a share of the cores, and no
    // fewer than some twenty thousand cells each.
    int processesFor(const Model& given) const
    {
        if (!install.parallel) {
            return 1;
        }
        long wanted = processesAsked;
        if (wanted <= 0) {
            const long cores = std::max(1U, std::thread::hardware_concurrency() / 2);
            double cells = 1.0;
            for (std::size_t i = 0; i < 3; ++i) {
                cells *= std::max(
                    1.0,
                    (given.space.max[i] - given.space.min[i]) / given.resolution);
            }
            wanted = std::min({cores, 8L, static_cast<long>(cells / 20000.0)});
        }
        return static_cast<int>(std::max(wanted, 1L));
    }

    // Hands over the monitors' values the function objects have written
    // since the last look: a row of each table a step of the solver, the
    // last row left while it runs -- it may be half written.
    void emitSamples(FrameSink& sink, bool finished)
    {
        if (model.monitors.empty()) {
            return;
        }
        const auto pressures =
            OpenFoam::readTable(readFile(folder / "postProcessing/pressure/0/p"));
        const auto heights =
            OpenFoam::readTable(readFile(folder / "postProcessing/height/0/height.dat"));
        bool anyPressure = false;
        bool anyHeight = false;
        for (const auto& monitor : model.monitors) {
            (monitor.kind == MonitorKind::Pressure ? anyPressure : anyHeight) = true;
        }
        // both are written each step, so their rows go together
        std::size_t rows = anyPressure ? pressures.size() : heights.size();
        if (anyPressure && anyHeight) {
            rows = std::min(pressures.size(), heights.size());
        }
        if (!finished && rows > 0) {
            --rows;
        }
        const double nan = std::numeric_limits<double>::quiet_NaN();
        for (; sampled < rows; ++sampled) {
            const auto* pressure = anyPressure ? &pressures[sampled] : nullptr;
            const auto* height = anyHeight ? &heights[sampled] : nullptr;
            std::vector<double> values;
            std::size_t p = 0;
            std::size_t h = 0;
            for (const auto& monitor : model.monitors) {
                if (monitor.kind == MonitorKind::Pressure) {
                    // time, then a value a probe
                    const std::size_t column = 1 + p++;
                    values.push_back(column < pressure->size() ? (*pressure)[column] : nan);
                }
                else {
                    // time, then for each location its height above the
                    // boundary and above the location: the second
                    const std::size_t column = 2 + 2 * h++;
                    values.push_back(column < height->size() ? (*height)[column] : nan);
                }
            }
            sink.sample((pressure ? pressure : height)->front(), values);
        }
    }

    // Hands over the frames the solver has finished writing: every time's
    // surface but the latest while it runs -- that one may be half written
    // -- and all of them once it is through.
    void emitFrames(FrameSink& sink, bool finished)
    {
        std::vector<std::pair<double, fs::path>> times;
        std::error_code ec;
        for (const auto& entry :
             fs::directory_iterator(folder / "postProcessing" / "freeSurface", ec)) {
            try {
                std::size_t used = 0;
                const std::string name = entry.path().filename().string();
                const double time = std::stod(name, &used);
                if (used == name.size() && !emitted.contains(name)) {
                    times.emplace_back(time, entry.path());
                }
            }
            catch (const std::exception&) {
            }
        }
        std::ranges::sort(times);
        const std::size_t ready = finished ? times.size() : (times.empty() ? 0 : times.size() - 1);
        for (std::size_t i = 0; i < ready; ++i) {
            Frame frame;
            frame.time = times[i].first;
            if (!OpenFoam::readSurfaceVtk(readFile(times[i].second / "water.vtk"), frame)) {
                if (!finished) {
                    return;  // not whole yet: the next look takes it
                }
                frame.points.clear();
                frame.triangles.clear();
            }
            sink.frame(frame);
            emitted.insert(times[i].second.filename().string());
        }
    }

    OpenFoamInstall install;
    // the preferences, as they were when the session was made
    bool keepAsked = false;
    long processesAsked = 0;
    Model model;
    Material liquid;  // a steady flow's
    OpenFoam::Case made;
    fs::path folder;
    bool keep = false;
    std::set<std::string> emitted;
    std::size_t sampled = 0;
    // each monitor's values so far and the time of the last, of a filled
    // space; and whether the solver was told to end past the model's end
    std::vector<std::vector<double>> seen;
    double seenTo = 0.0;
    bool stopAsked = false;
    // a flow through time: how far its log is read, and its steps so far
    std::size_t logRead = 0;
    double lastStep = 0.0;
    // a steady flow: how far its log is read for the residuals
    bool residualsStarted = false;
    std::size_t residualsRead = 0;
    std::vector<std::pair<double, double>> steps;
};
}  // namespace

Capabilities OpenFoamBackend::capabilities() const
{
    Capabilities can;
    can.results = ResultKind::Surface;
    can.freeSurface = true;
    can.steady = true;
    can.unsteady = true;
    // of a fluid filling its space; under a free surface the case says no
    can.forces = true;
    can.heat = true;
    can.buoyancy = true;
    can.inProcess = false;
    return can;
}

Availability OpenFoamBackend::availability() const
{
    const OpenFoamInstall& found = install();
    Availability availability;
    availability.available = found.found;
    availability.reason = found.searched;
    availability.version = found.version;
    return availability;
}

std::unique_ptr<Session> OpenFoamBackend::createSession() const
{
    return std::make_unique<OpenFoamSession>(install());
}

std::string OpenFoamBackend::viscousFault(const std::string& preamble,
                                          bool cleanEnvironment,
                                          const std::string& shell)
{
    const auto said = [](double along, double across) {
        char text[320];
        std::snprintf(text,
                      sizeof(text),
                      "it computes viscous flow wrongly -- the same flow along a duct loses "
                      "%.1f%% more pressure laid along x than along y, as conda-forge's "
                      "build of v2412 does; a mended build is what Download OpenFOAM "
                      "installs",
                      100.0 * (along / across - 1.0));
        return std::string(text);
    };
    // what was tested before is not tested again
    const std::string tested = testedOf(preamble, cleanEnvironment, shell);
    const fs::path kept = verdictsFile();
    if (!tested.empty()) {
        std::ifstream in(kept);
        for (std::string line; std::getline(in, line);) {
            const auto tab = line.find('\t');
            if (tab != std::string::npos && line.substr(0, tab) == tested) {
                double along = 0.0;
                double across = 0.0;
                std::istringstream values(line.substr(tab + 1));
                if (values >> along >> across) {
                    return OpenFoam::sameLoss(along, across) ? std::string() : said(along, across);
                }
            }
        }
    }
    fs::path base;
    try {
        const fs::path temp = fs::path(App::Application::getTempPath());
        for (int attempt = 0; attempt < 1000 && base.empty(); ++attempt) {
            const fs::path candidate = temp
                / ("FluidCheck_" + std::to_string(QCoreApplication::applicationPid()) + "_"
                   + std::to_string(attempt));
            if (fs::create_directory(candidate)) {
                base = candidate;
            }
        }
    }
    catch (const std::exception&) {
        return {};
    }
    if (base.empty()) {
        return {};
    }
    std::string notStarted;
    const double along = ductRun(preamble, cleanEnvironment, shell, base, 0, notStarted);
    const double across = notStarted.empty()
        ? ductRun(preamble, cleanEnvironment, shell, base, 1, notStarted)
        : std::numeric_limits<double>::quiet_NaN();
    std::error_code ec;
    fs::remove_all(base, ec);
    if (!notStarted.empty()) {
        // its programs do not start: refused, and not kept as a verdict
        return "its programs do not start (" + notStarted + ")";
    }
    if (!(along > 0.0) || !(across > 0.0)) {
        return {};  // not seen: not refused
    }
    if (!tested.empty()) {
        fs::create_directories(kept.parent_path(), ec);
        std::ofstream out(kept, std::ios::app);
        char values[80];
        std::snprintf(values, sizeof(values), "%.9g %.9g", along, across);
        out << tested << '\t' << values << '\n';
    }
    return OpenFoam::sameLoss(along, across) ? std::string() : said(along, across);
}

std::string OpenFoamBackend::faultAt(const std::string& place)
{
    if (std::string missing = mpiMissingAt(place); !missing.empty()) {
        return missing;
    }
    const std::string preamble = preambleOf(place);
    return preamble.empty() ? std::string() : viscousFault(preamble, true, shellOf(place));
}

std::string OpenFoamBackend::mpiMissing(const std::string& bin,
                                        const std::vector<std::string>& dllFolders)
{
    std::error_code ec;
    const fs::path folder(bin);
    const fs::path used = folder / "libPstream.dll";
    if (!fs::is_regular_file(used, ec)) {
        return {};
    }
    // what the library asks for: an import names its DLL in ASCII
    std::string bytes = readFile(used);
    std::ranges::transform(bytes, bytes.begin(), [](unsigned char c) {
        return static_cast<char>(std::tolower(c));
    });
    if (bytes.find("msmpi.dll") == std::string::npos) {
        return {};
    }
    // the serial stand-in copied over it, as ESI's notes say to do by hand
    const fs::path dummy = folder / "libPstream.dll-dummy";
    if (fs::is_regular_file(dummy, ec) && readFile(dummy) == readFile(used)) {
        return {};
    }
    if (fs::exists(folder / "msmpi.dll", ec)) {
        return {};
    }
    for (const auto& other : dllFolders) {
        if (!other.empty() && fs::exists(fs::path(other) / "msmpi.dll", ec)) {
            return {};
        }
    }
    return "it was built for Microsoft MPI, which is not installed on this computer, so none "
           "of its programs can start. Installing Microsoft MPI (it needs administrator "
           "rights) mends that; for runs on one processor, the stand-in library that OpenFOAM "
           "ships beside it does too: copy libPstream.dll-dummy over libPstream.dll in "
        + folder.string();
}

std::string OpenFoamBackend::mpiMissingAt(const std::string& place)
{
    std::error_code ec;
    const fs::path at(place);
    // the OpenFOAM's own folder: of its etc/bashrc, or the folder itself,
    // or the newest inside the MSYS2 of ESI's build
    fs::path project;
    if (fs::is_regular_file(at, ec)) {
        project = at.parent_path().parent_path();
    }
    else if (fs::exists(at / "etc" / "bashrc", ec)) {
        project = at;
    }
    else {
        for (const auto& found :
             globbed(at / "msys64" / "home" / "ofuser" / "OpenFOAM", "OpenFOAM-")) {
            if (fs::exists(found / "etc" / "bashrc", ec)) {
                project = found;
                break;
            }
        }
    }
    if (project.empty()) {
        return {};
    }
    std::vector<std::string> system;
    if (const char* root = std::getenv("SystemRoot"); root && *root) {
        system.push_back((fs::path(root) / "System32").string());
        system.emplace_back(root);
    }
    for (const auto& platform : fs::directory_iterator(project / "platforms", ec)) {
        std::string missing = mpiMissing((platform.path() / "bin").string(), system);
        if (!missing.empty()) {
            return missing;
        }
    }
    return {};
}

const OpenFoamInstall& OpenFoamBackend::install()
{
    const std::lock_guard lock(installMutex);
    if (!installKnown) {
        installFound = search();
        installKnown = true;
    }
    return installFound;
}

void OpenFoamBackend::refresh()
{
    const std::lock_guard lock(installMutex);
    installKnown = false;
}

std::string OpenFoamBackend::downloadFolder()
{
    return (fs::path(App::Application::getUserAppDataDir()) / "Fluid" / "openfoam").string();
}

std::vector<std::string> OpenFoamBackend::esiPlaces(const std::vector<std::string>& roots)
{
    std::vector<std::string> places;
    for (const auto& root : roots) {
        if (root.empty()) {
            continue;
        }
        // the installer's default (measured on g1pro, 2026-12-07), then the
        // folder its shortcut script names
        for (const char* vendor : {"Keysight", "Keysight-OpenCFD"}) {
            for (const auto& found : globbed(fs::path(root) / vendor / "OpenFOAM", "v")) {
                places.push_back(found.string());
            }
        }
    }
    return places;
}

std::vector<std::string> OpenFoamBackend::usualPlaces()
{
    std::vector<std::string> places {downloadFolder()};
#ifdef _WIN32
    // ESI's Windows installer (v2606), as a user under %APPDATA%; Program
    // Files the same way as an administrator, not seen
    std::vector<std::string> roots;
    for (const char* root : {"APPDATA", "ProgramFiles"}) {
        if (const char* at = std::getenv(root)) {
            roots.emplace_back(at);
        }
    }
    for (auto& found : esiPlaces(roots)) {
        places.push_back(std::move(found));
    }
    return places;
#endif
    for (const auto& found : globbed("/usr/lib/openfoam", "openfoam")) {
        places.push_back(found.string());
    }
    for (const auto& found : globbed("/opt", "openfoam")) {
        places.push_back(found.string());
    }
    for (const auto& found : globbed("/opt/OpenFOAM", "OpenFOAM-")) {
        places.push_back(found.string());
    }
    if (const char* home = std::getenv("HOME")) {
        for (const auto& found : globbed(fs::path(home) / "OpenFOAM", "OpenFOAM-")) {
            places.push_back(found.string());
        }
    }
    return places;
}
