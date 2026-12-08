# SPDX-License-Identifier: LGPL-2.1-or-later

"""OpenFOAM for the fluid workbench, when there is none on this machine
(docs/FluidSimulation.md sec 13, ruling 4): never shipped with us -- it is
GPL -- but offered as a download the user starts. On Linux it is a conda
package, put in a folder of the workbench's own by micromamba (or a conda or
mamba already here): our own build of conda-forge's recipe
(Thundereal/openfoam-feedstock, in the realthunder channel), since
conda-forge's computes viscous flow wrongly (sec 14.2) and the backend
refuses it; what it runs on comes from conda-forge. On Windows it is ESI's
own build: ESI's installer, fetched, checked and started here, which the
user steps through; the backend runs it through the MSYS2 bash it ships
(sec 14.57)."""

import glob
import hashlib
import os
import platform
import shlex
import shutil

import FreeCAD as App

translate = App.Qt.translate

# our build of it and no other: conda-forge's own is numbered below 100.
# 101 is the split: openfoam holds what runs, openfoam-dev the headers,
# wmake and tutorials, which the workbench never uses (sec 14.67)
PACKAGE = "openfoam=2606=*_101"
CHANNELS = ("realthunder", "conda-forge")
# ESI's Windows build, cross-compiled with MinGW: v2606 and no other. ESI's
# link sends on to SourceForge's mirrors; the file is checked against this
# size and sum before it is started (docs/FluidSimulation.md sec 14.57)
WINDOWS_VERSION = "v2606"
WINDOWS_INSTALLER = "https://dl.openfoam.com/source/v2606/OpenFOAM-v2606-windows-mingw.exe"
WINDOWS_INSTALLER_SIZE = 203083004
WINDOWS_INSTALLER_SHA256 = "020321d58b42e1d2ad0b616cdde17f92503608edd902388fb8c73e94e9cb1e25"
# where the download may be sent: these hosts and their own subdomains
WINDOWS_HOSTS = ("dl.openfoam.com", "sourceforge.net")
# What the download says it is. Qt sends no User-Agent and SourceForge
# refuses a request without one (HTTP 403, measured 2026-12-05); curl's
# default agent was let through the whole chain. One fixed, generic
# curl-style string: it names neither this program nor its version.
WINDOWS_AGENT = "curl/8.5.0"
MICROMAMBA = (
    "https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-{}"
)


def downloadFolder():
    """Where the download goes, and the backend looks."""
    return os.path.join(App.getUserAppDataDir(), "Fluid", "openfoam")


def toolsFolder():
    return os.path.join(App.getUserAppDataDir(), "Fluid", "tools")


def installerFile():
    """Where ESI's installer is kept while it is needed."""
    return os.path.join(
        App.getUserAppDataDir(), "Fluid", "downloads", WINDOWS_INSTALLER.rsplit("/", 1)[1]
    )


def hostAllowed(url):
    """Whether the download may go to that address: https, and one of
    WINDOWS_HOSTS or a subdomain of one."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(
        host == h or host.endswith("." + h) for h in WINDOWS_HOSTS
    )


def lookedText(reason):
    """What the dialog says when OpenFOAM is still not found after the
    installer: the backend's reason, and the hint to start the installer
    again -- except when the install was found and refused for want of
    Microsoft MPI (sec 14.59), which running the installer again does not
    mend."""
    if "Microsoft MPI" in reason:
        return reason
    return translate(
        "Fluid",
        "{}\nIf the installer did not finish, press Start the Installer Again; "
        "the download is kept.",
    ).format(reason or translate("Fluid", "OpenFOAM was not found."))


STAND_IN_SAID = "copy libPstream.dll-dummy over libPstream.dll in "


def standInFolder(reason):
    """The bin folder of an ESI build refused for want of Microsoft MPI, as
    the backend's reason names it (sec 14.59), when its stand-in library is
    there to copy; empty otherwise."""
    at = reason.find(STAND_IN_SAID)
    if at < 0:
        return ""
    # the folder runs to the end of its sentence -- a full stop and a space,
    # a full stop at the end, or the end -- and a folder's own name may hold
    # either, so each end is tried and the first folder with the stand-in wins
    rest = reason[at + len(STAND_IN_SAID) :]
    ends = [k for k in range(len(rest)) if rest[k] == "." and rest[k + 1 : k + 2] in ("", " ")]
    for end in ends + [len(rest)]:
        folder = rest[:end]
        if os.path.isfile(os.path.join(folder, "libPstream.dll-dummy")):
            return folder
    return ""


# where the library in use is kept when ESI's -msmpi is not that library
STAND_IN_BEFORE = "libPstream.dll-before-one-processor"


def _same(a, b):
    try:
        with open(a, "rb") as f, open(b, "rb") as g:
            return f.read() == g.read()
    except OSError:
        return False


def standInPlan(folder):
    """Where the libPstream.dll in use is kept before the stand-in is copied
    over it, and whether that file is still to be written: ESI's own
    libPstream.dll-msmpi when there is none or it is that library (as ESI
    ships it); else STAND_IN_BEFORE, never overwritten. (name, write, why):
    why is not empty when nothing may be copied."""
    lib = os.path.join(folder, "libPstream.dll")
    msmpi = lib + "-msmpi"
    if not os.path.exists(msmpi):
        return "libPstream.dll-msmpi", True, ""
    if _same(lib, msmpi) or _same(lib, lib + "-dummy"):
        return "libPstream.dll-msmpi", False, ""
    before = os.path.join(folder, STAND_IN_BEFORE)
    if not os.path.exists(before):
        return STAND_IN_BEFORE, True, ""
    if _same(lib, before):
        return STAND_IN_BEFORE, False, ""
    return (
        STAND_IN_BEFORE,
        False,
        translate(
            "Fluid",
            "Nothing was copied: libPstream.dll in {} is neither OpenFOAM's "
            "libPstream.dll-msmpi nor the {} kept there before, and neither of them is "
            "overwritten. Copy libPstream.dll-dummy over libPstream.dll by hand if you "
            "want it.",
        ).format(folder, STAND_IN_BEFORE),
    )


def standInQuestion(folder):
    """What the user is asked before the stand-in is copied (sec 14.63),
    naming the file that will hold the library in use."""
    kept = standInPlan(folder)[0]
    return translate(
        "Fluid",
        "OpenFOAM's programs in\n{folder}\ncannot start: they are built for Microsoft MPI, "
        "which is not installed on this computer.\n\n"
        "OpenFOAM ships a stand-in library for runs on one processor beside them. "
        "This copies libPstream.dll-dummy over libPstream.dll in that folder. "
        "The libPstream.dll there now is kept beside it as {kept}. "
        "Studies then run on one processor.\n\n"
        "To undo it, copy {kept} over libPstream.dll in that folder, "
        "or install Microsoft MPI and do the same.\n\n"
        "Copy the stand-in now?",
    ).format(folder=folder, kept=kept)


def useStandIn(folder):
    """Copies the stand-in library over libPstream.dll in folder, keeping
    the library in use first as standInPlan() says; no kept file is ever
    overwritten. Empty when done, else why nothing changed."""
    lib = os.path.join(folder, "libPstream.dll")
    dummy = lib + "-dummy"
    if not os.path.isfile(dummy):
        return translate("Fluid", "There is no libPstream.dll-dummy in {}.").format(folder)
    kept, write, why = standInPlan(folder)
    if why:
        return why
    try:
        if write:
            shutil.copy2(lib, os.path.join(folder, kept))
        shutil.copyfile(dummy, lib)
    except OSError as e:
        return translate(
            "Fluid",
            "Nothing was copied: {} cannot be written here ({}). Copy libPstream.dll-dummy "
            "over libPstream.dll in that folder by hand, as an administrator if it "
            "asks.",
        ).format(folder, e.strerror or e)
    return ""


def checkInstaller(path):
    """Empty when the file at path is the installer our source names, by size
    and sha256; else why not. A file that is not it is removed."""
    if not os.path.isfile(path):
        return translate("Fluid", "The installer is not there: {}").format(path)
    size = os.path.getsize(path)
    if size != WINDOWS_INSTALLER_SIZE:
        os.remove(path)
        return translate(
            "Fluid", "The download has the wrong size ({} bytes, not {}); it was removed."
        ).format(size, WINDOWS_INSTALLER_SIZE)
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != WINDOWS_INSTALLER_SHA256:
        os.remove(path)
        return translate(
            "Fluid",
            "The download's sha256 sum is not the one ESI's {} installer has; "
            "it was removed and not started.",
        ).format(WINDOWS_VERSION)
    return ""


def installerCommand(path):
    """The installer as it is, with no switches: its own pages, as the user."""
    return path, []


def processAlive(pid):
    """Whether the process numbered pid is still running."""
    if windows():
        import ctypes

        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def dropInstaller():
    """Removes the kept installer and any part of one."""
    path = installerFile()
    for each in (path, path + ".part"):
        if os.path.exists(each):
            os.remove(each)


def windows():
    """Whether OpenFOAM comes from ESI's Windows installer here."""
    return platform.system() == "Windows"


def supported():
    """Whether the download can be made on this machine; and why not."""
    if windows():
        return True, ""
    if platform.system() == "Darwin":
        # ruled 2026-12-05 (docs/FluidSimulation.md sec 14.58)
        return False, translate(
            "Fluid",
            "OpenFOAM is not supported on macOS in this release, so the studies that need "
            "it run on Linux and Windows only.",
        )
    if platform.system() != "Linux":
        return False, translate("Fluid", "The OpenFOAM download is for Linux and Windows.")
    if not condaSubdir():
        return False, translate(
            "Fluid", "The OpenFOAM download is for 64 bit Intel, AMD and ARM processors only."
        )
    return True, ""


def condaSubdir():
    """The conda platform of this Linux machine our build is made for:
    linux-64 or linux-aarch64 (sec 14.64); empty for any other."""
    machine = platform.machine()
    if machine in ("x86_64", "AMD64"):
        return "linux-64"
    if machine in ("aarch64", "arm64"):
        return "linux-aarch64"
    return ""


def condaTool():
    """A micromamba, mamba or conda already on this machine, or None."""
    for name in ("micromamba", "mamba", "conda"):
        found = shutil.which(name)
        if found:
            return found
    return None


def priorityFlag(tool):
    """What makes the tool take our package where the machine's own settings
    say strict channel priority: mamba and micromamba then refuse a build
    that is in one channel when the name is in two, whichever comes first
    (measured, mamba 2.5.0); conda does not, and has no such flag."""
    if os.path.basename(tool or "").startswith("conda"):
        return ""
    return " --channel-priority flexible"


def installScript(folder=None, tool=None):
    """The shell script that makes the download: the installer fetched and
    checked when there is none here, the package installed into the folder,
    the parallel layer mended. Its last line says DONE."""
    folder = folder or downloadFolder()
    lines = ["set -e"]
    fetched = tool is None
    tools = toolsFolder()
    # a micromamba of our own keeps what it fetches in the tools folder, and
    # it is removed after the install (the install's files are links to it
    # or copies of it); a conda or mamba of the user's keeps its own cache
    cache = os.path.join(tools, "mamba")
    home = os.path.join(tools, "home")
    if fetched:
        # the script removes this folder: only ever the workbench's own, an
        # absolute path inside the user's data folder
        own = os.path.join(App.getUserAppDataDir(), "Fluid")
        if not (
            tools
            and os.path.isabs(tools)
            and os.path.normpath(tools).startswith(os.path.normpath(own) + os.sep)
        ):
            raise ValueError("not the workbench's own tools folder: %r" % tools)
        url = MICROMAMBA.format(condaSubdir() or "linux-64")
        tool = os.path.join(tools, "micromamba")
        q = shlex.quote
        lines += [
            "mkdir -p %s" % q(tools),
            "echo 'Fetching micromamba'",
            "curl -fL --retry 3 -o %s %s" % (q(tool + ".part"), q(url)),
            "curl -fL --retry 3 -o %s %s" % (q(tool + ".sha256"), q(url + ".sha256")),
            # the published sum, against a download cut short or mangled
            # (set -e: a failed cut or a wrong sum ends the script here)
            "sum=$(cut -d' ' -f1 %s)" % q(tool + ".sha256"),
            "printf '%%s  %%s\\n' \"$sum\" %s | sha256sum -c -" % q(tool + ".part"),
            "mv %s %s" % (q(tool + ".part"), q(tool)),
            "chmod +x %s" % q(tool),
            "export MAMBA_ROOT_PREFIX=%s" % q(cache),
            # micromamba also keeps ~/.mamba/pkgs among its package folders and
            # registers what it makes in ~/.conda/environments.txt (seen on a
            # Jetson): both pointed inside the tools folder too
            "export CONDA_PKGS_DIRS=%s" % q(os.path.join(cache, "pkgs")),
            "export HOME=%s" % q(home),
        ]
    q = shlex.quote
    lines += [
        "echo %s" % q("Installing %s from %s into %s" % (PACKAGE, " and ".join(CHANNELS), folder)),
        "%s create -y -p %s %s --override-channels%s %s"
        % (
            q(tool),
            q(folder),
            " ".join("-c " + q(channel) for channel in CHANNELS),
            priorityFlag(tool),
            q(PACKAGE),
        ),
    ]
    if fetched:
        lines += [
            "echo 'Removing the packages it fetched'",
            "%s clean -a -y" % q(tool),
            "rm -rf %s %s" % (q(cache), q(home)),
        ]
    lines += [
        "echo DONE",
    ]
    return "\n".join(lines) + "\n"


def fixParallel(folder=None):
    """conda-forge's OpenFOAM looks for its MPI layer in lib/sys-mpich and
    ships it in lib/mpich-<version>, so every program loads the serial
    stand-in and a parallel run stops at once. A link under the name looked
    for mends it. True when the link was made; False when there was nothing
    to mend."""
    lib = os.path.join(folder or downloadFolder(), "lib")
    wanted = os.path.join(lib, "sys-mpich")
    if os.path.lexists(wanted):
        return False
    shipped = sorted(
        d
        for d in glob.glob(os.path.join(lib, "mpich-*"))
        if os.path.exists(os.path.join(d, "libPstream.so"))
    )
    if not shipped:
        return False
    os.symlink(os.path.basename(shipped[-1]), wanted)
    return True


def explanation():
    """What the download is, for the user to agree to."""
    if windows():
        return translate(
            "Fluid",
            "OpenFOAM is the solver this study runs on. It is free software under the GNU "
            "General Public License, made by OpenCFD and others, and is not part of this "
            "program: it runs as programs of its own.\n\n"
            "Download and Install will:\n"
            "1. Download OpenCFD's Windows installer, {name} ({mb} MB), from "
            "dl.openfoam.com, served by SourceForge's mirrors (sourceforge.net). It is "
            "OpenCFD's installer, not ours.\n"
            "2. Check it against the sum this program carries, and only then start it.\n"
            "3. Open the installer's own pages: step through them and keep the folder it "
            "suggests. It installs OpenFOAM {version} with the MSYS2 it runs in. With "
            "administrator rights it also installs Microsoft MPI (MS-MPI), which running "
            "on several processors needs; without it studies run on one.\n"
            "4. Look for OpenFOAM when the installer closes.\n\n"
            "The installer is kept in\n{file}\nuntil OpenFOAM is found, then removed.",
        ).format(
            name=WINDOWS_INSTALLER.rsplit("/", 1)[1],
            mb=round(WINDOWS_INSTALLER_SIZE / 1e6),
            file=installerFile(),
            version=WINDOWS_VERSION,
        )
    # what it takes, as measured: the install itself, on x86_64 here and on
    # ARM on a Jetson (sec 14.64), of the split build 101 (sec 14.67)
    if condaSubdir() == "linux-aarch64":
        size = translate("Fluid", "about 250 MB to fetch and 1.2 GB on disk")
    else:
        size = translate("Fluid", "about 210 MB to fetch and 0.95 GB on disk")
    return translate(
        "Fluid",
        "OpenFOAM is the solver this study runs on. It is free software under the GNU "
        "General Public License, made by OpenCFD and others, and is not part of this "
        "program: it runs as programs of its own.\n\n"
        "The download takes OpenFOAM v2606, built by us from conda-forge's recipe "
        "with its viscous flow put right, {size}, into\n{folder}\n"
        "Deleting the folder removes it.\n\n"
        "It is installed by a conda, mamba or micromamba found on this machine, which "
        "keeps what it fetches in its own package cache, as it is set up to. When "
        "there is none, micromamba is fetched first from its project's releases on "
        "GitHub, checked against the sum published there, and kept in\n{tools}\n"
        "with the packages it fetches there, removed after the install. Nothing else "
        "outside these folders is changed.",
    ).format(size=size, folder=downloadFolder(), tools=toolsFolder())
