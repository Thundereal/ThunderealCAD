# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2026 Mario Passaglia <mpassaglia[at]cbc.uba.ar>         *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

__title__ = "Abstract base class for the work with solvers and meshers"
__author__ = "Mario Passaglia"
__url__ = "https://www.freecad.org"


from PySide.QtCore import QProcess
from abc import ABC, abstractmethod
import os
import tempfile

import FreeCAD


class ObjectTools(ABC):
    """Abstract base class for the work with solvers and meshers"""

    def __init__(self, obj):
        obj.Tool = self
        self.obj = obj
        self.model_file = ""
        self.process = QProcess()
        # the object's document was closed: nothing to run for any more
        self.abandoned = False
        # what the last run's program left out though it ended well, in words
        self.result_problem = ""
        # what it left out beside a result that is there, in words
        self.result_note = ""
        self.analysis = obj.getParentGroup()
        self.fem_param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem")
        self._create_working_directory()

        self.process.finished.connect(self._process_finished)

    def _create_working_directory(self):
        """
        Create working directory according to preferences
        """
        if not os.path.isdir(self.obj.WorkingDirectory):
            gen_param = self.fem_param.GetGroup("General")
            if gen_param.GetBool("UseTempDirectory", True):
                self.obj.WorkingDirectory = tempfile.mkdtemp(prefix="fem_")
            elif gen_param.GetBool("UseBesideDirectory", False):
                root, ext = os.path.splitext(self.obj.Document.FileName)
                if root:
                    self.obj.WorkingDirectory = os.path.join(root, self.obj.Label)
                    os.makedirs(self.obj.WorkingDirectory, exist_ok=True)
                else:
                    # file not saved, use temporary
                    self.obj.WorkingDirectory = tempfile.mkdtemp(prefix="fem_")
            elif gen_param.GetBool("UseCustomDirectory", False):
                sub_dir = self.obj.Document.Name + "-" + self.obj.Label
                base_dir = gen_param.GetString("CustomDirectoryPath")
                # no custom directory, use home directory
                if not base_dir:
                    base_dir = FreeCAD.ConfigGet("UserHomePath")
                self.obj.WorkingDirectory = os.path.join(base_dir, sub_dir)
                os.makedirs(self.obj.WorkingDirectory, exist_ok=True)

    @abstractmethod
    def prepare(self):
        pass

    @abstractmethod
    def compute(self):
        pass

    @abstractmethod
    def update_properties(self):
        pass

    def missing_results(self):
        """
        The names of the files without which there is no result, of those that
        the program did not leave in the working directory
        """
        return []

    def missing_outputs(self):
        """
        The names of the files that the program leaves beside its result and
        that are not there. The result is taken without them
        """
        return []

    def programs(self):
        """
        The programs the tool starts, as femsolver.settings names them
        """
        return []

    def start_problem(self):
        """
        Why the tool cannot run, in words for the user: which of its programs
        is not there and where to set its path. Empty if they all are
        """
        from femsolver import settings

        return settings.missing_program(self.programs())

    def run(self, blocking=False):
        self.prepare()
        self.compute()
        if blocking:
            return self.process.waitForFinished(-1)
        return None

    def abandon(self):
        """
        The object's document is being closed: stop the program, and take no
        result from it, nothing is left to load one into. Its process finishes
        later, as after any kill
        """
        self.abandoned = True
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()

    def _remove_old(self, path):
        """
        Remove a file that the last run left, a link itself and not what it leads
        to. In a run's way it would be taken for the new result: one that stays
        is an error, and the run does not start
        """
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as err:
            raise RuntimeError(
                "{}, of an earlier run, cannot be removed: {}. "
                "The solver was not started.".format(path, err.strerror or err)
            )

    def _remove_old_folder(self, folder, is_own):
        """
        Remove from a folder the files a run makes, is_own(name), and the
        folder where nothing else is in it. No link is followed: one in the
        folder's place goes, what it leads to stays
        """
        if os.path.islink(folder):
            self._remove_old(folder)
            return
        # (os.path.isjunction() is of Python 3.12)
        if getattr(os.path, "isjunction", lambda path: False)(folder):
            try:
                os.rmdir(folder)
            except OSError as err:
                raise RuntimeError(
                    "{} cannot be removed: {}. The solver was not started.".format(
                        folder, err.strerror or err
                    )
                )
            return
        if not os.path.isdir(folder):
            return
        for name in os.listdir(folder):
            if is_own(name):
                self._remove_old(os.path.join(folder, name))
        if not os.listdir(folder):
            os.rmdir(folder)

    def _process_finished(self, code, status):
        if self.abandoned:
            return
        self.result_problem = ""
        self.result_note = ""
        if status == QProcess.ExitStatus.NormalExit and code == 0:
            missing = self.missing_results()
            if missing:
                # nothing is made in the document for a result there is not
                self.result_problem = "The solver ended without a result: no {} in {}".format(
                    ", no ".join(missing), self.obj.WorkingDirectory
                )
                FreeCAD.Console.PrintError(self.result_problem + "\n")
                return
            missing = self.missing_outputs()
            if missing:
                self.result_note = "The solver left no {} in {}".format(
                    ", no ".join(missing), self.obj.WorkingDirectory
                )
                FreeCAD.Console.PrintWarning(self.result_note + "\n")
            self.update_properties()
