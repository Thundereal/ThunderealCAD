# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2024 Mario Passaglia <mpassaglia[at]cbc.uba.ar>         *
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

__title__ = "FreeCAD FEM base task panel with logging"
__author__ = "Mario Passaglia"
__url__ = "https://www.freecad.org"

## @package base_femlogtaskpanel
#  \ingroup FEM
#  \brief base task panel for logging

from abc import ABC, abstractmethod
import weakref

from PySide import QtCore
from PySide import QtGui

import FreeCAD
import FemGui

from femtools.femutils import getOutputWinColor

from . import base_femtaskpanel


class _Thread(QtCore.QThread):
    """
    Class for thread and subprocess manipulation
    'tool' argument must be  an object with 'compute', 'prepare', 'update_properties' methods
    and a 'process' attribute of type QProcess object
    """

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.prepare_ok = False

    def run(self):
        try:
            self.tool.prepare()
            self.prepare_ok = True
        except Exception as e:
            self.prepare_ok = False
            if not self.tool.abandoned:
                FreeCAD.Console.PrintError("{}\n".format(e))


class _CloseObserver:
    """
    Tells a panel that its document is being closed. The panel is not kept by it
    """

    def __init__(self, panel):
        self.document = panel.obj.Document.Name
        self.tool = panel.tool
        self.panel = weakref.ref(panel)

    def slotDeletedDocument(self, document):
        if document.Name != self.document:
            return
        self.document = None
        self.tool.abandon()
        panel = self.panel()
        if panel:
            panel.document_closed()
        # not from in here, where the observer is being called
        QtCore.QTimer.singleShot(0, lambda: FreeCAD.removeDocumentObserver(self))


class _BaseLogTaskPanel(base_femtaskpanel._BaseTaskPanel, ABC):
    """
    Abstract base class for TaskPanel with logging
    """

    def __init__(self, obj):
        super().__init__(obj)
        self.tool = obj.Tool
        self.timer = QtCore.QTimer()
        self.elapsed = QtCore.QElapsedTimer()
        self._thread = _Thread(self.tool)

        if hasattr(self, "form"):
            self.text_log = self.form.te_output
            self.text_time = self.form.l_time
        else:
            self.text_log = None
            self.text_time = None

    # the panels whose document was closed while their thread ran: a thread
    # must not be deleted before it ends
    _closing = set()

    def document_closed(self):
        """
        The document is being closed, and the panel with it. The tool stops its
        program; what still comes from it, or from the thread, only ends the run
        """
        self.timer.stop()
        self.text_log = None
        self.text_time = None
        if self._thread.isRunning():
            self._closing.add(self)

    def setup_connections(self):
        FreeCAD.addDocumentObserver(_CloseObserver(self))
        QtCore.QObject.connect(self._thread, QtCore.SIGNAL("started()"), self.thread_started)
        QtCore.QObject.connect(self._thread, QtCore.SIGNAL("finished()"), self.thread_finished)
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("errorOccurred(QProcess::ProcessError)"),
            self.process_failed,
        )
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("errorOccurred(QProcess::ProcessError)"),
            self.stop_timer,
        )
        QtCore.QObject.connect(self.tool.process, QtCore.SIGNAL("started()"), self.process_started)
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("finished(int,QProcess::ExitStatus)"),
            self.process_finished,
        )
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("finished(int,QProcess::ExitStatus)"),
            self.stop_timer,
        )
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("readyReadStandardOutput()"),
            self.write_output,
        )
        QtCore.QObject.connect(
            self.tool.process,
            QtCore.SIGNAL("readyReadStandardError()"),
            self.write_error,
        )
        QtCore.QObject.connect(self.timer, QtCore.SIGNAL("timeout()"), self.update_timer_text)

    def thread_started(self):
        if self.text_log:
            self.text_log.clear()
        self.write_log("Prepare process...\n", QtGui.QColor(getOutputWinColor("Text")))
        QtGui.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)

    def thread_finished(self):
        QtGui.QApplication.restoreOverrideCursor()
        if self.tool.abandoned:
            self._closing.discard(self)
            return None
        if self._thread.prepare_ok:
            self.write_log("Preparation finished\n", QtGui.QColor(getOutputWinColor("Text")))
            self.preparation_finished()
        else:
            self.timer.stop()
            self.write_log("Preparation failed.\n", QtGui.QColor(getOutputWinColor("Error")))
            return None

    def preparation_finished(self):
        self.compute()

    def compute(self):
        """
        Start the program; the log says why it was not, where the tool refuses
        """
        try:
            self.tool.compute()
        except RuntimeError as e:
            self.stop_timer()
            FreeCAD.Console.PrintError("{}\n".format(e))
            self.write_log("{}\n".format(e), QtGui.QColor(getOutputWinColor("Error")))

    def process_finished(self, code, status):
        if status == QtCore.QProcess.ExitStatus.NormalExit:
            if code != 0:
                self.write_log(
                    "Process finished with errors. Result not updated\n",
                    QtGui.QColor(getOutputWinColor("Error")),
                )
                return
            if self.tool.result_problem:
                self.write_log(
                    self.tool.result_problem + "\n", QtGui.QColor(getOutputWinColor("Error"))
                )
                return
            if self.tool.result_note:
                self.write_log(
                    self.tool.result_note + "\n", QtGui.QColor(getOutputWinColor("Warning"))
                )
            self.write_log("Process finished\n", QtGui.QColor(getOutputWinColor("Text")))

    def process_started(self):
        QtGui.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        self.write_log("Start process...\n", QtGui.QColor(getOutputWinColor("Text")))

    def process_failed(self, error):
        match error:
            case QtCore.QProcess.ProcessError.FailedToStart:
                reason = self.tool.start_problem() or self.tool.process.errorString()
                self.write_log(
                    "Process failed to start. {}\n".format(reason),
                    QtGui.QColor(getOutputWinColor("Error")),
                )
            case QtCore.QProcess.ProcessError.Crashed:
                self.write_log("Process crashed\n", QtGui.QColor(getOutputWinColor("Error")))
            case _:
                self.write_log("Process failed\n", QtGui.QColor(getOutputWinColor("Error")))

    def write_output(self):
        self.write_log(
            self.tool.process.readAllStandardOutput().data().decode("utf-8", "replace"),
            QtGui.QColor(getOutputWinColor("Logging")),
        )

    def write_error(self):
        self.write_log(
            self.tool.process.readAllStandardError().data().decode("utf-8", "replace"),
            QtGui.QColor(getOutputWinColor("Error")),
        )

    def write_log(self, data, color):
        if not self.text_log:
            return

        cursor = QtGui.QTextCursor(self.text_log.document())
        cursor.beginEditBlock()
        cursor.movePosition(QtGui.QTextCursor.End)
        fmt = QtGui.QTextCharFormat()
        fmt.setForeground(color)
        cursor.mergeCharFormat(fmt)
        cursor.insertText(data)
        cursor.endEditBlock()
        self.text_log.ensureCursorVisible()

    def warn(self, text):
        """
        Say why a button did nothing, in the log too: the Report view may be closed
        """
        FreeCAD.Console.PrintWarning(text)
        self.write_log(text, QtGui.QColor(getOutputWinColor("Warning")))

    @abstractmethod
    def set_object_params(self):
        pass

    @abstractmethod
    def get_object_params(self):
        pass

    def getStandardButtons(self):
        button_value = (
            QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Apply | QtGui.QDialogButtonBox.Cancel
        )
        return button_value

    def accept(self):
        if (
            self._thread.isRunning()
            or self.tool.process.state() != QtCore.QProcess.ProcessState.NotRunning
        ):
            self.warn("Process still running\n")
            return None

        self.timer.stop()
        QtGui.QApplication.restoreOverrideCursor()
        self.set_object_params()
        return super().accept()

    def reject(self):
        # self_thread may be blocking
        if self._thread.isRunning():
            return None
        self.timer.stop()
        QtGui.QApplication.restoreOverrideCursor()
        if self.tool.process.state() != QtCore.QProcess.ProcessState.NotRunning:
            self.tool.process.kill()
            FreeCAD.Console.PrintWarning("Process aborted\n")
        else:
            return super().reject()

    def clicked(self, button):
        if button == QtGui.QDialogButtonBox.Apply:
            if (
                self._thread.isRunning()
                or self.tool.process.state() != QtCore.QProcess.ProcessState.NotRunning
            ):
                self.warn("Process already running. It was not started a second time.\n")
                return None

            self.apply()

    def modifyStandardButtons(self, box):
        btn_apply = box.button(QtGui.QDialogButtonBox.Apply)
        btn_apply.setText(FreeCAD.Qt.translate("FEM", "Run"))

    def can_start(self):
        """
        Whether the tool's programs are there; the log says which one is not
        """
        problem = self.tool.start_problem()
        if problem:
            if self.text_log:
                self.text_log.clear()
            self.write_log(
                "Process failed to start. {}\n".format(problem),
                QtGui.QColor(getOutputWinColor("Error")),
            )
        return not problem

    def apply(self):
        if self.can_start():
            self.run_process()

    def update_timer_text(self):
        if self.text_time:
            self.text_time.setText(f"Time: {self.elapsed.elapsed()/1000:4.1f} s")

    def stop_timer(self, *reason):
        self.timer.stop()
        QtGui.QApplication.restoreOverrideCursor()

    def run_process(self):
        self.set_object_params()
        self.elapsed.start()
        self.update_timer_text()
        self.timer.start(100)

        self._thread.start()

    def get_version(self):
        full_message = self.tool.version()
        QtGui.QMessageBox.information(None, "{} - Info".format(self.tool.name), full_message)


class _BaseWorkerTaskPanel(_BaseLogTaskPanel):
    """
    Abstract base class for TaskPanel with logging and file input edition
    """

    def __init__(self, obj):
        super().__init__(obj)
        self.prepared = False
        self.run_complete = False

        # add document observer to detect properties changes
        FreeCAD.addDocumentObserver(self.observer)

    def setup_connections(self):
        super().setup_connections()

        QtCore.QObject.connect(
            self.form.ckb_working_directory,
            QtCore.SIGNAL("toggled(bool)"),
            self.working_directory_toggled,
        )
        QtCore.QObject.connect(
            self.form.pb_write_input, QtCore.SIGNAL("clicked()"), self.write_input_clicked
        )
        QtCore.QObject.connect(
            self.form.pb_edit_input, QtCore.SIGNAL("clicked()"), self.edit_input_clicked
        )
        QtCore.QObject.connect(
            self.form.fc_working_directory,
            QtCore.SIGNAL("fileNameSelected(QString)"),
            self.working_directory_selected,
        )
        QtCore.QObject.connect(
            self.form,
            QtCore.SIGNAL("destroyed()"),
            lambda: FreeCAD.removeDocumentObserver(self.observer),
        )

    def document_closed(self):
        super().document_closed()
        # its object is about to go
        FreeCAD.removeDocumentObserver(self.observer)

    def preparation_finished(self):
        # override base class method to not auto compute
        self.prepared = True
        self.form.pb_edit_input.setEnabled(True)
        if not self.run_complete:
            self.timer.stop()
        else:
            super().preparation_finished()

    def apply(self):
        if not self.can_start():
            return
        self.text_log.clear()
        self.elapsed.restart()
        if self.prepared:
            self.timer.start(100)
            self.compute()
        else:
            # run complete process if 'Apply' is pressed without
            # previously write the input files
            self.run_complete = True
            super().apply()

    def set_widgets(self):
        "fill the widgets"

        self.form.fc_working_directory.setProperty("fileName", self.obj.WorkingDirectory)
        self.form.ckb_working_directory.setChecked(False)
        self.form.gpb_working_directory.setVisible(False)

    def working_directory_selected(self):
        self.obj.WorkingDirectory = self.form.fc_working_directory.property("fileName")
        # if empty, use preferences
        if not self.obj.WorkingDirectory:
            self.tool._create_working_directory()

    def write_input_clicked(self):
        self.prepared = False
        self.run_complete = False
        self.run_process()

    def edit_input_clicked(self):
        gen_param = self.tool.fem_param.GetGroup("General")
        ext_editor_path = gen_param.GetString("ExternalEditorPath", "")
        if not ext_editor_path:
            FemGui.open(self.tool.model_file)
        else:
            ext_editor_process = QtCore.QProcess()
            ext_editor_process.start(ext_editor_path, [self.tool.model_file])
            ext_editor_process.waitForFinished(-1)

    def working_directory_toggled(self, bool_value):
        self.form.gpb_working_directory.setVisible(bool_value)


class _WorkerObserver:
    def __init__(self, task):
        self.task = task
        self.groups = []

    def slotChangedObject(self, observed, prop):
        if observed == self.task.obj and (observed.getGroupOfProperty(prop) in self.groups):
            self.task.prepared = False
