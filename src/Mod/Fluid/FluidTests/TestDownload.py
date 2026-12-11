# SPDX-License-Identifier: LGPL-2.1-or-later

# The offer to download OpenFOAM (docs/FluidSimulation.md sec 13, ruling 4):
# what the installer is told to do, and the package's parallel layer mended.
# Nothing is fetched here.

import hashlib
import os
import platform
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import FreeCAD as App

import FluidOpenFoam


class TestDownload(unittest.TestCase):
    def test_folder_is_the_workbench_own(self):
        folder = FluidOpenFoam.downloadFolder()
        self.assertTrue(folder.startswith(App.getUserAppDataDir()))
        self.assertTrue(folder.endswith(os.path.join("Fluid", "openfoam")))
        with mock.patch.object(
            FluidOpenFoam.platform, "system", return_value="Linux"
        ), mock.patch.object(FluidOpenFoam.platform, "machine", return_value="x86_64"):
            self.assertIn(folder, FluidOpenFoam.explanation())
            self.assertIn("General Public License", FluidOpenFoam.explanation())
            # the version it installs, and what that takes (sec 14.62, 14.67)
            text = FluidOpenFoam.explanation()
            self.assertIn("OpenFOAM v2606", text)
            self.assertIn("about 210 MB to fetch and 0.95 GB on disk", text)
            self.assertIn("=2606=", FluidOpenFoam.PACKAGE)

    def test_windows_is_esi_installer(self):
        """On Windows the offer is ESI's own installer, v2606 and no other,
        fetched by the dialog (docs/FluidSimulation.md sec 14.57); on macOS
        there is none."""
        with mock.patch.object(FluidOpenFoam.platform, "system", return_value="Windows"):
            self.assertTrue(FluidOpenFoam.windows())
            self.assertEqual(FluidOpenFoam.supported(), (True, ""))
            text = FluidOpenFoam.explanation()
            # what is fetched, how big, from where, whose it is, what it does
            self.assertIn("OpenFOAM-v2606-windows-mingw.exe", text)
            self.assertIn("203 MB", text)
            self.assertIn("dl.openfoam.com", text)
            self.assertIn("sourceforge.net", text)
            self.assertIn("not ours", text)
            self.assertIn("General Public License", text)
            self.assertIn("MS-MPI", text)
            self.assertIn("administrator", text)
            self.assertIn(FluidOpenFoam.installerFile(), text)
        url = FluidOpenFoam.WINDOWS_INSTALLER
        self.assertTrue(url.startswith("https://dl.openfoam.com/source/v2606/"))
        self.assertNotIn("latest", url)
        self.assertEqual(len(FluidOpenFoam.WINDOWS_INSTALLER_SHA256), 64)
        # no OpenFOAM on macOS this release (sec 14.58), said in one sentence
        with mock.patch.object(FluidOpenFoam.platform, "system", return_value="Darwin"):
            can, why = FluidOpenFoam.supported()
            self.assertFalse(can)
            self.assertIn("not supported on macOS in this release", why)
            self.assertEqual(why.count(". "), 0)

    def test_mpi_reason_shown_as_it_is(self):
        """After the installer, a refusal for want of Microsoft MPI is shown
        as the backend words it, without telling the user to run the
        installer again; any other reason keeps that hint."""
        mpi = (
            "The OpenFOAM at C:/x is not used: it was built for Microsoft MPI, which is "
            "not installed on this computer, so none of its programs can start."
        )
        self.assertEqual(FluidOpenFoam.lookedText(mpi), mpi)
        other = FluidOpenFoam.lookedText("OpenFOAM was not found. Looked in: C:/y")
        self.assertIn("Start the Installer Again", other)
        self.assertIn("Looked in: C:/y", other)
        self.assertIn("Start the Installer Again", FluidOpenFoam.lookedText(""))

    def test_stand_in_copied_on_the_users_word(self):
        """Refused for want of Microsoft MPI, ESI's build can be put to runs
        on one processor by the stand-in library it ships: the folder is read
        from the reason, the question names what changes and how to undo it,
        ESI's own library is kept beside it, and the check passes after
        (sec 14.63). Files only: nothing is run."""
        import FluidApp
        from FluidTests.TestStudy import TestBackends

        TestBackends.msMpiAbsent(self)
        folder = tempfile.mkdtemp(prefix="of. v2606 ")
        self.addCleanup(shutil.rmtree, folder, True)
        foam = os.path.join(folder, "foam")
        bin = TestBackends.builtForMsMpi(foam)
        lib = os.path.join(bin, "libPstream.dll")
        kept = lib + "-msmpi"
        with open(lib, "rb") as f:
            shipped = f.read()
        why = FluidApp.checkOpenFoam(foam)
        # the folder is in the reason, as the check and the search give it
        self.assertEqual(FluidOpenFoam.standInFolder(why), bin)
        searched = "The OpenFOAM at %s is not used: %s. Looked in: %s (not used)." % (
            foam,
            why,
            foam,
        )
        self.assertEqual(FluidOpenFoam.standInFolder(searched), bin)
        self.assertEqual(FluidOpenFoam.standInFolder("OpenFOAM was not found."), "")
        # the question before anything changes
        question = FluidOpenFoam.standInQuestion(bin)
        for said in (bin, "libPstream.dll-dummy", "libPstream.dll-msmpi", "one processor"):
            self.assertIn(said, question)
        self.assertIn("To undo it, copy libPstream.dll-msmpi over libPstream.dll", question)
        # the copy: ESI's library kept beside it, the stand-in in its place
        self.assertEqual(FluidOpenFoam.useStandIn(bin), "")
        with open(lib, "rb") as f, open(lib + "-dummy", "rb") as g:
            self.assertEqual(f.read(), g.read())
        with open(kept, "rb") as f:
            self.assertEqual(f.read(), shipped)
        self.assertNotIn("Microsoft MPI", FluidApp.checkOpenFoam(foam))
        # pressed again: ESI's kept copy is not overwritten with the stand-in
        self.assertEqual(FluidOpenFoam.useStandIn(bin), "")
        with open(kept, "rb") as f:
            self.assertEqual(f.read(), shipped)
        # ESI's own layout: its -msmpi is the library as installed, and stays
        esi = TestBackends.builtForMsMpi(os.path.join(folder, "esi"))
        shutil.copyfile(
            os.path.join(esi, "libPstream.dll"), os.path.join(esi, "libPstream.dll-msmpi")
        )
        self.assertIn(
            "libPstream.dll-msmpi over libPstream.dll", FluidOpenFoam.standInQuestion(esi)
        )
        self.assertEqual(FluidOpenFoam.useStandIn(esi), "")
        with open(os.path.join(esi, "libPstream.dll-msmpi"), "rb") as f:
            self.assertEqual(f.read(), shipped)
        self.assertFalse(os.path.exists(os.path.join(esi, FluidOpenFoam.STAND_IN_BEFORE)))
        # an -msmpi that is not the library in use: the library is kept under
        # a name of its own first, and the undo names that file
        other = TestBackends.builtForMsMpi(os.path.join(folder, "other"))
        with open(os.path.join(other, "libPstream.dll-msmpi"), "wb") as f:
            f.write(b"ESI")
        before = os.path.join(other, FluidOpenFoam.STAND_IN_BEFORE)
        question = FluidOpenFoam.standInQuestion(other)
        self.assertIn("copy %s over libPstream.dll" % FluidOpenFoam.STAND_IN_BEFORE, question)
        self.assertNotIn("libPstream.dll-msmpi over libPstream.dll", question)
        self.assertEqual(FluidOpenFoam.useStandIn(other), "")
        with open(os.path.join(other, "libPstream.dll-msmpi"), "rb") as f:
            self.assertEqual(f.read(), b"ESI")
        with open(before, "rb") as f:
            self.assertEqual(f.read(), shipped)
        # and that name is never overwritten: with it there too, nothing is
        # copied, and it says so
        third = TestBackends.builtForMsMpi(os.path.join(folder, "third"))
        with open(os.path.join(third, "libPstream.dll-msmpi"), "wb") as f:
            f.write(b"ESI")
        with open(os.path.join(third, FluidOpenFoam.STAND_IN_BEFORE), "wb") as f:
            f.write(b"OLD")
        failed = FluidOpenFoam.useStandIn(third)
        self.assertIn(FluidOpenFoam.STAND_IN_BEFORE, failed)
        with open(os.path.join(third, "libPstream.dll"), "rb") as f:
            self.assertEqual(f.read(), shipped)
        with open(os.path.join(third, FluidOpenFoam.STAND_IN_BEFORE), "rb") as f:
            self.assertEqual(f.read(), b"OLD")
        # no stand-in there: nothing changes, and it says why
        bare = TestBackends.builtForMsMpi(os.path.join(folder, "bare"))
        os.remove(os.path.join(bare, "libPstream.dll-dummy"))
        failed = FluidOpenFoam.useStandIn(bare)
        self.assertIn("libPstream.dll-dummy", failed)
        self.assertFalse(os.path.exists(os.path.join(bare, "libPstream.dll-msmpi")))
        # a folder this user cannot write: nothing changes, and it says so
        if os.name != "nt" and os.geteuid() != 0:
            locked = TestBackends.builtForMsMpi(os.path.join(folder, "locked"))
            os.chmod(locked, 0o555)
            try:
                failed = FluidOpenFoam.useStandIn(locked)
            finally:
                os.chmod(locked, 0o755)
            self.assertIn(locked, failed)
            self.assertFalse(os.path.exists(os.path.join(locked, "libPstream.dll-msmpi")))

    def test_installer_hosts(self):
        """The download follows redirects to ESI's site and SourceForge's
        mirrors only, and over https only."""
        allowed = FluidOpenFoam.hostAllowed
        self.assertTrue(allowed(FluidOpenFoam.WINDOWS_INSTALLER))
        self.assertTrue(
            allowed("https://sourceforge.net/projects/openfoam/files/v2606/x.exe/download")
        )
        self.assertTrue(allowed("https://downloads.sourceforge.net/project/openfoam/v2606/x.exe"))
        self.assertTrue(allowed("https://twds.dl.sourceforge.net/project/openfoam/v2606/x.exe"))
        self.assertFalse(allowed("http://downloads.sourceforge.net/project/openfoam/x.exe"))
        self.assertFalse(allowed("https://evilsourceforge.net/x.exe"))
        self.assertFalse(allowed("https://sourceforge.net.example.com/x.exe"))
        self.assertFalse(allowed("https://example.com/OpenFOAM-v2606-windows-mingw.exe"))
        self.assertFalse(allowed("file:///C:/x.exe"))
        self.assertFalse(allowed("not a url"))

    def test_download_agent_is_curl_style(self):
        """The download sends one fixed, generic curl-style agent, the one
        measured through the whole chain: curl's default (curl/8.5.0) was let
        through, Qt's request with no agent was refused (HTTP 403) at
        sourceforge.net. It names neither this program nor its version."""
        self.assertEqual(FluidOpenFoam.WINDOWS_AGENT, "curl/8.5.0")
        self.assertFalse(hasattr(FluidOpenFoam, "clientName"))

    def test_installer_checked_before_it_runs(self):
        """A file of the wrong size or sum is refused, and removed; only the
        file whose sum our source carries passes. Nothing is fetched or run."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "OpenFOAM-v2606-windows-mingw.exe")
            self.assertIn("not there", FluidOpenFoam.checkInstaller(path))
            with open(path, "wb") as f:
                f.write(b"MZ" + b"x" * 98)
            self.assertIn("size", FluidOpenFoam.checkInstaller(path))
            self.assertFalse(os.path.exists(path))
            with open(path, "wb") as f:
                f.write(b"MZ" + b"x" * 98)
            with mock.patch.object(FluidOpenFoam, "WINDOWS_INSTALLER_SIZE", 100):
                self.assertIn("sum", FluidOpenFoam.checkInstaller(path))
                self.assertFalse(os.path.exists(path))
                with open(path, "wb") as f:
                    f.write(b"MZ" + b"x" * 98)
                with open(path, "rb") as f:
                    digest = hashlib.sha256(f.read()).hexdigest()
                with mock.patch.object(FluidOpenFoam, "WINDOWS_INSTALLER_SHA256", digest):
                    self.assertEqual(FluidOpenFoam.checkInstaller(path), "")
                    self.assertTrue(os.path.exists(path))

    def test_installer_runs_as_itself(self):
        """The installer is started as it is: no switch that hides its pages
        or picks its folder, and nothing that asks for elevation."""
        path = os.path.join("C:\\x", "OpenFOAM-v2606-windows-mingw.exe")
        program, args = FluidOpenFoam.installerCommand(path)
        self.assertEqual(program, path)
        self.assertEqual(args, [])

    def test_installer_watched_until_it_closes(self):
        """The dialog sees the installer close by its process number."""
        self.assertTrue(FluidOpenFoam.processAlive(os.getpid()))
        # a program that ends at once and is there on every machine: Windows
        # has no `true` (one on PATH is Git's), and sys.executable is FreeCAD
        # itself, not a Python
        if os.name == "nt":
            done = subprocess.Popen([os.environ.get("ComSpec", "cmd.exe"), "/c", "exit 0"])
        else:
            done = subprocess.Popen(["true"])
        done.wait()
        self.assertFalse(FluidOpenFoam.processAlive(done.pid))

    def test_installer_kept_until_found(self):
        """The installer is kept in the workbench's own downloads folder until
        OpenFOAM is found after it, then removed."""
        path = FluidOpenFoam.installerFile()
        self.assertTrue(path.startswith(App.getUserAppDataDir()))
        self.assertTrue(
            path.endswith(os.path.join("Fluid", "downloads", "OpenFOAM-v2606-windows-mingw.exe"))
        )
        with tempfile.TemporaryDirectory() as folder:
            kept = os.path.join(folder, "OpenFOAM-v2606-windows-mingw.exe")
            with open(kept, "wb") as f:
                f.write(b"MZ")
            open(kept + ".part", "wb").close()
            with mock.patch.object(FluidOpenFoam, "installerFile", return_value=kept):
                FluidOpenFoam.dropInstaller()
            self.assertEqual(os.listdir(folder), [])

    def test_script_with_a_tool_already_here(self):
        script = FluidOpenFoam.installScript("/data/of", "/usr/bin/mamba")
        lines = script.splitlines()
        self.assertEqual(lines[0], "set -e")
        self.assertNotIn("curl", script)
        self.assertIn(
            "/usr/bin/mamba create -y -p /data/of -c realthunder -c conda-forge "
            "--override-channels --channel-priority flexible 'openfoam=2606=*_101'",
            lines,
        )
        # conda has no such flag, and needs none
        self.assertIn(
            "/opt/conda/bin/conda create -y -p /data/of -c realthunder -c conda-forge "
            "--override-channels 'openfoam=2606=*_101'",
            FluidOpenFoam.installScript("/data/of", "/opt/conda/bin/conda").splitlines(),
        )
        self.assertEqual(lines[-1], "echo DONE")
        # a conda or mamba of the user's keeps its own cache, as it is set up
        self.assertNotIn("MAMBA_ROOT_PREFIX", script)
        self.assertNotIn(" clean ", script)

    def test_fetched_micromamba_keeps_nothing_outside(self):
        """A micromamba the download fetches keeps its packages in the
        workbench's tools folder and removes them after the install: what is
        left outside the OpenFOAM folder is the tools folder and micromamba
        alone (sec 14.65)."""
        with mock.patch.object(FluidOpenFoam.platform, "machine", return_value="x86_64"):
            lines = FluidOpenFoam.installScript("/data/of", None).splitlines()
        tools = FluidOpenFoam.toolsFolder()
        cache = os.path.join(tools, "mamba")
        tool = os.path.join(tools, "micromamba")
        home = os.path.join(tools, "home")
        q = shlex.quote
        root = lines.index("export MAMBA_ROOT_PREFIX=%s" % q(cache))
        # its package folders and its home too: micromamba otherwise writes
        # ~/.mamba/pkgs and registers the install in ~/.conda/environments.txt
        # (seen on the Jetson, 2026-12-07)
        self.assertLess(
            lines.index("export CONDA_PKGS_DIRS=%s" % q(os.path.join(cache, "pkgs"))), root + 3
        )
        self.assertLess(lines.index("export HOME=%s" % q(home)), root + 3)
        install = [k for k, line in enumerate(lines) if " create -y -p " in line][0]
        clean = lines.index("%s clean -a -y" % q(tool))
        removed = lines.index("rm -rf %s %s" % (q(cache), q(home)))
        self.assertLess(root, install)
        self.assertLess(install, clean)
        self.assertLess(clean, removed)
        self.assertEqual(lines[-1], "echo DONE")
        with mock.patch.object(FluidOpenFoam.platform, "system", return_value="Linux"):
            text = FluidOpenFoam.explanation()
        self.assertIn("its own package cache", text)
        self.assertIn("removed after the install", text)
        self.assertNotIn("nothing outside that folder is changed", text)
        # a folder whose name holds a quote, a space or a $: every path is
        # quoted, and the removal takes exactly the two folders, no more
        odd = os.path.join(os.sep, "home", "o'brien $x", "data")
        with mock.patch.object(App, "getUserAppDataDir", return_value=odd), mock.patch.object(
            FluidOpenFoam.platform, "machine", return_value="x86_64"
        ):
            oddtools = FluidOpenFoam.toolsFolder()
            oddlines = FluidOpenFoam.installScript(os.path.join(odd, "Fluid", "openfoam"), None)
        oddlines = oddlines.splitlines()
        rm = [shlex.split(line) for line in oddlines if line.startswith("rm ")]
        self.assertEqual(
            rm, [["rm", "-rf", os.path.join(oddtools, "mamba"), os.path.join(oddtools, "home")]]
        )
        for line in oddlines:
            # every line parses back as the shell reads it
            shlex.split(line)
        create = [shlex.split(line) for line in oddlines if " create -y -p " in line][0]
        self.assertEqual(create[4], os.path.join(odd, "Fluid", "openfoam"))
        # the folder removed is only ever the workbench's own: with a tools
        # folder that is empty, relative or not the workbench's, no script
        for bad in ("", "tools", os.path.join("relative", "Fluid", "tools"), os.sep, "/tmp"):
            with mock.patch.object(FluidOpenFoam, "toolsFolder", return_value=bad):
                with self.assertRaises(ValueError):
                    FluidOpenFoam.installScript("/data/of", None)

    def test_linux_on_intel_amd_and_arm(self):
        """The download is our build for 64 bit Intel and AMD processors and
        for 64 bit ARM ones (sec 14.64); micromamba, when fetched, is the
        one for the machine."""
        with mock.patch.object(FluidOpenFoam.platform, "system", return_value="Linux"):
            for machine, subdir in (
                ("x86_64", "linux-64"),
                ("AMD64", "linux-64"),
                ("aarch64", "linux-aarch64"),
                ("arm64", "linux-aarch64"),
            ):
                with mock.patch.object(FluidOpenFoam.platform, "machine", return_value=machine):
                    self.assertEqual(FluidOpenFoam.supported(), (True, ""))
                    self.assertEqual(FluidOpenFoam.condaSubdir(), subdir)
                    fetch = [
                        line
                        for line in FluidOpenFoam.installScript("/data/of", None).splitlines()
                        if line.startswith("curl ")
                    ]
                    self.assertTrue(shlex.split(fetch[0])[-1].endswith("/micromamba-" + subdir))
                    self.assertTrue(
                        shlex.split(fetch[1])[-1].endswith("/micromamba-%s.sha256" % subdir)
                    )
                    # what it takes, as measured for each (sec 14.62, 14.64, 14.67)
                    text = FluidOpenFoam.explanation()
                    if subdir == "linux-64":
                        self.assertIn("about 210 MB to fetch and 0.95 GB on disk", text)
                    else:
                        self.assertIn("about 250 MB to fetch and 1.2 GB on disk", text)
            for machine in ("ppc64le", "riscv64", "i686"):
                with mock.patch.object(FluidOpenFoam.platform, "machine", return_value=machine):
                    can, why = FluidOpenFoam.supported()
                    self.assertFalse(can)
                    self.assertIn("64 bit Intel, AMD and ARM processors", why)
                    self.assertEqual(FluidOpenFoam.condaSubdir(), "")

    def test_script_fetches_and_checks_the_installer(self):
        with mock.patch.object(FluidOpenFoam.platform, "machine", return_value="x86_64"):
            script = FluidOpenFoam.installScript("/data/of", None)
        lines = script.splitlines()
        tool = os.path.join(FluidOpenFoam.toolsFolder(), "micromamba")
        fetch = [k for k, line in enumerate(lines) if line.startswith("curl ")]
        check = [k for k, line in enumerate(lines) if "sha256sum -c" in line]
        install = [k for k, line in enumerate(lines) if " create -y -p " in line]
        self.assertEqual(len(fetch), 2)
        self.assertEqual(len(check), 1)
        self.assertEqual(len(install), 1)
        # fetched, checked against the published sum, and only then run
        self.assertLess(fetch[-1], check[0])
        self.assertLess(check[0], install[0])
        self.assertEqual(shlex.split(lines[install[0]])[:2], [tool, "create"])
        self.assertIn("micromamba-linux-64", lines[fetch[0]])
        self.assertIn("https://", lines[fetch[0]])

    # The download, and so the mend after it, is Linux's only (supported()),
    # and os.symlink needs Developer Mode or elevation on Windows.
    @unittest.skipIf(platform.system() == "Windows", "the OpenFOAM download is for Linux")
    def test_parallel_layer_mended(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        lib = os.path.join(folder, "lib")
        os.makedirs(os.path.join(lib, "dummy"))
        # nothing shipped: nothing to mend
        self.assertFalse(FluidOpenFoam.fixParallel(folder))
        os.makedirs(os.path.join(lib, "mpich-3.3"))
        self.assertFalse(FluidOpenFoam.fixParallel(folder))
        open(os.path.join(lib, "mpich-3.3", "libPstream.so"), "w").close()
        self.assertTrue(FluidOpenFoam.fixParallel(folder))
        self.assertTrue(os.path.islink(os.path.join(lib, "sys-mpich")))
        self.assertTrue(os.path.exists(os.path.join(lib, "sys-mpich", "libPstream.so")))
        # once is enough
        self.assertFalse(FluidOpenFoam.fixParallel(folder))
