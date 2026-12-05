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
import shutil

import FreeCAD as App

translate = App.Qt.translate

# our build of it and no other: conda-forge's own is numbered below 100
PACKAGE = "openfoam=2412=*_100"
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
    if platform.machine() not in ("x86_64", "AMD64"):
        return False, translate(
            "Fluid", "conda-forge has OpenFOAM for 64 bit Intel and AMD processors only."
        )
    return True, ""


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
    if tool is None:
        tools = toolsFolder()
        url = MICROMAMBA.format("linux-64")
        tool = os.path.join(tools, "micromamba")
        lines += [
            "mkdir -p '%s'" % tools,
            "echo 'Fetching micromamba'",
            "curl -fL --retry 3 -o '%s.part' '%s'" % (tool, url),
            "curl -fL --retry 3 -o '%s.sha256' '%s.sha256'" % (tool, url),
            # the published sum, against a download cut short or mangled
            "echo \"$(cut -d' ' -f1 '%s.sha256')  %s.part\" | sha256sum -c -" % (tool, tool),
            "mv '%s.part' '%s'" % (tool, tool),
            "chmod +x '%s'" % tool,
        ]
    lines += [
        "echo 'Installing %s from %s into %s'" % (PACKAGE, " and ".join(CHANNELS), folder),
        "'%s' create -y -p '%s' %s --override-channels%s '%s'"
        % (
            tool,
            folder,
            " ".join("-c " + channel for channel in CHANNELS),
            priorityFlag(tool),
            PACKAGE,
        ),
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
    return translate(
        "Fluid",
        "OpenFOAM is the solver this study runs on. It is free software under the GNU "
        "General Public License, made by OpenCFD and others, and is not part of this "
        "program: it runs as programs of its own.\n\n"
        "The download takes OpenFOAM v2412 as packaged by conda-forge and built again by "
        "us with its viscous flow put right, about 230 MB to "
        "fetch and 1.1 GB on disk, into\n{}\n"
        "and nothing outside that folder is changed. Deleting the folder removes it.\n\n"
        "It is installed by a conda, mamba or micromamba found on this machine; when "
        "there is none, micromamba is fetched first from its project's releases on "
        "GitHub, checked against the sum published there, and kept in\n{}",
    ).format(downloadFolder(), toolsFolder())
