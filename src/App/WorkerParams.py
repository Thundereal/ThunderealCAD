# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************
'''Auto code generator for the settings of the worker processes, in
Preferences/Workers (docs/WorkerProcess.md).

The first table generated at build time: the class is written into the build
tree by generate_from_cog() (src/App/CMakeLists.txt) out of
WorkerParams.cog.h and WorkerParams.cog.cpp, and nothing generated is
committed.
'''
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Tools'))
import params_utils

from params_utils import ParamBool, ParamInt, ParamFloat, ParamString

NameSpace = 'App'
ClassName = 'WorkerParams'
ParamPath = 'User parameter:BaseApp/Preferences/Workers'
ClassDoc = 'Convenient class to obtain the settings of the worker processes'
# A signal of the class's own, after its values are current: code that
# follows a change of these settings listens to it, not to the user
# parameter's signal, which comes first (docs/ParamThreads.md sec 5)
Signal = True

# Defaults are the ones every reader used before this table, one for each
# entry (docs/ParamThreads.md). Entries whose doc starts "Test only:" are set
# by tests and by no page. CacheDiskLimitMB, CacheDiskLimitBytes and
# WorkerMinSeconds are read by the animation's workers from
# Preferences/Animation, not from here.
Params = [
    # The switches, on the Document preferences page and the status bar
    ParamBool('Enabled', True,
        title='Use worker processes',
        doc="Let worker processes take recomputes, edits, exports, checks and meshing off the "
            "main window. Off, all of it runs in the main program; idle workers end at once, and "
            "a job already running finishes and its result is applied. The worker button in the "
            "status bar switches it too."),
    ParamInt('Workers', -1,
        title='Worker processes per document',
        doc="Most worker processes a document may run at once. -1: the\n"
            "machine's thread count less one, from 1 to 8; 0 switches workers\n"
            "off; at most 64. Read when a document's workers start."),
    ParamString('Command', '',
        title='Worker console program',
        doc="Path of the console program run as a worker or helper process.\n"
            "Empty: the console program beside this one. Read when a document's\n"
            "workers take a copy, and by the helpers at each change of this group."),
    ParamBool('RecomputeCommand', True,
        title='Recompute in a worker process',
        doc="Run Refresh, and the recompute offered after opening a document that needs one, in "
            "a worker process. The window stays usable meanwhile, and the result appears when it "
            "is ready. Off, they run in the main program."),
    ParamBool('RecomputeEdits', True,
        title='Recompute long edits in a worker process',
        doc="A property edit whose recompute is expected to take at least\n"
            "RecomputeEditSeconds recomputes in a worker process, the window\n"
            "staying usable; a shorter one is made at once, as before."),
    ParamFloat('RecomputeEditSeconds', 0.5,
        title='Long edit threshold (s)',
        doc="Seconds an edit's recompute is expected to take, from the last time\n"
            "it was made, before it goes to a worker (RecomputeEdits on). An edit\n"
            "reaching an object that crashed a worker goes to one however short."),
    ParamBool('ExportCommand', True,
        title='Export in a worker process',
        doc="Export writes STEP, IGES, BREP and mesh files in a worker process,\n"
            "from the design as it was when asked for: the window stays usable,\n"
            "and the status bar says when the file is written."),
    ParamString('ExportModules', 'Import;ImportGui;Part;Mesh',
        title='Modules that export in a worker',
        doc="Export modules, separated by semicolons, whose exports may go to a\n"
            "worker process; any other exports here. Of ImportGui, only STEP and\n"
            "IGES go to a worker."),
    ParamBool('CheckCommand', True,
        title='Check geometry in a worker process',
        doc="Check Geometry runs its checks in a worker process: the window stays\n"
            "usable meanwhile, and the results are shown when they are ready."),

    # Meshing helpers (Part's mesh service)
    ParamBool('MeshInWorker', True,
        title='Mesh shapes in a helper process',
        doc="Shapes are meshed for display in a helper process, so a crash in\n"
            "the mesher does not take this process down; a shape that ends its\n"
            "helper or runs past MeshTimeout is left unmeshed. Off, meshing runs\n"
            "here. Takes effect at once."),
    ParamFloat('MeshTimeout', 120.0,
        title='Mesh helper time limit (s)',
        doc="Seconds a helper may take to mesh one shape before it is ended; the\n"
            "shape is then left unmeshed and not tried again. Takes effect at once."),
    ParamInt('ServiceWorkers', 0,
        title='Helper processes at most',
        doc="Most helper processes (meshing) running at once. 0: one for each\n"
            "thread the machine runs at once, at least 2. None while Enabled is\n"
            "off. Read again at each change of this group."),
    ParamInt('ServiceWorkersKept', 2,
        title='Helper processes kept when idle',
        doc="Helper processes kept running however long they are idle; the\n"
            "others end once idle for ServiceIdleSeconds."),
    ParamFloat('ServiceIdleSeconds', 30.0,
        title='Helper idle time before ending (s)',
        doc="Seconds an idle helper beyond ServiceWorkersKept stays before it\n"
            "ends; it is started again when wanted."),

    # How long workers stay
    ParamFloat('IdleSeconds', 30.0,
        title='Worker idle time before quitting (s)',
        doc="Seconds an idle worker process stays before it quits. 0 asks for no\n"
            "idle worker and keeps none open (KeepOpen)."),
    ParamBool('KeepOpen', True,
        title='Keep the last worker with the document open',
        doc="A document's last worker, idle past IdleSeconds, stays with its copy\n"
            "of the document open, so the next job starts sooner, while memory\n"
            "allows (KeepOpenMemoryUse, KeepOpenPressure). Off, it quits too."),
    ParamFloat('KeepOpenMemoryUse', 85.0,
        title='Keep-open memory limit (percent)',
        doc="A worker is kept open only while the machine's memory in use is\n"
            "below this percent; above it, kept workers go one at a time."),
    ParamInt('KeepOpenPressure', 1,
        title='Keep-open memory pressure level',
        doc="A worker is kept open only while the system reports its memory\n"
            "pressure below this level: 1 low, 2 critical. 0 does not ask."),
    ParamFloat('KeepOpenCheckSeconds', 2.0,
        title='Keep-open memory check interval (s)',
        doc="Seconds between the checks, while a worker is kept open, that\n"
            "memory still allows it. At least 0.05."),
    ParamBool('Standby', True,
        title='Start a standby worker ahead of need',
        doc="One worker process is started ahead of need and stands by, ready,\n"
            "for the first document that wants a worker. Off, none stands by."),
    ParamBool('BootSandbox', True,
        title='Boot the expression sandbox in workers',
        doc="A worker boots the expression sandbox while it waits for work,\n"
            "instead of at the first expression of its first job. Read as a\n"
            "worker starts; a change retires the standby worker."),
    ParamBool('EndDropped', True,
        title='End workers on dropped jobs',
        doc="A worker making a job that was dropped (an edit made it stale) is\n"
            "ended once it has run longer than EndDroppedAfter. Off, every worker\n"
            "finishes its job."),
    ParamFloat('EndDroppedAfter', 2.0,
        title='Least run before a dropped job ends (s)',
        doc="Seconds a worker must have run on a dropped job before it is ended;\n"
            "the larger of this and the average worker start time."),
    ParamFloat('MoveWhenIdleSeconds', 2.0,
        title='Update workers after quiet time (s)',
        doc="Seconds a document stays quiet after a change before its running\n"
            "workers move to the newer copy of the design. 0: off."),
    ParamFloat('ReadySeconds', 300.0,
        title='Worker ready timeout (s)',
        doc="Seconds a worker started, or told to open or move, may take to say\n"
            "it is ready before it is ended. 0: never. Not counted in a job."),
    ParamFloat('QuitSeconds', 30.0,
        title='Worker quit timeout (s)',
        doc="Seconds a worker told to quit may take before it is ended. 0: never."),

    # How a recompute is shared out
    ParamFloat('SplitSeconds', 2.0,
        title='Split recompute saving threshold (s)',
        doc="A recompute is split over several workers only when that saves at\n"
            "least this many seconds. 0 never splits."),
    ParamFloat('JoinSeconds', 0.05,
        title='Cheap join threshold (s)',
        doc="Objects expected to take at most this many seconds, used only by\n"
            "joins, are made here rather than in a split's parts, so that what\n"
            "they gather can split. 0: off."),
    ParamString('RecomputeHereTypes', '',
        title='Types always recomputed here',
        doc="Objects whose type name starts with one of these words, separated by spaces, are "
            "always recomputed in the main program, never in a worker process. Empty by default; "
            "TechDraw keeps every TechDraw object here."),
    ParamBool('RecomputeMeshes', True,
        title='Workers mesh recompute results',
        doc="A recompute's job carries how the view meshes each object, so the\n"
            "worker meshes the results and this process does not."),
    ParamBool('HandOverRisky', True,
        title='Send crash-prone recomputes to workers',
        doc="A recompute asked by a script or the console that reaches an object\n"
            "which crashed a worker before is made by a worker first and waited\n"
            "for. Off, it is made here."),
    ParamInt('RiskyClearAfter', 3,
        title='Clean recomputes to clear a crash mark',
        doc="Crash-free worker recomputes after which an object that once crashed a worker "
            "process counts as safe again; its recomputes are then no longer sent to a worker on "
            "its account. A new crash starts the count over. 0 keeps the mark for good."),
    ParamBool('FrameMeshes', True,
        title='Workers mesh animation frames',
        doc="An animation's frame jobs carry how the view meshes each object, so\n"
            "the worker meshes the frames as the view would."),

    # The copy workers take
    ParamBool('FromLog', True,
        title='Workers copy from the transaction log',
        doc="Workers get the design as a version of the document's transaction\n"
            "log, without a save. Off, a saved copy is used, for comparison."),
    ParamBool('ReuseVersion', True,
        title='Reuse an unchanged log version',
        doc="When nothing changed since a log version (an open or a save),\n"
            "workers take that version instead of a new one."),
    ParamBool('ReadStore', True,
        title="Workers read from the log's store",
        doc="Workers read the design's version from this process's log store\n"
            "themselves. Off, it is written out as a folder for them to open."),
    ParamBool('CopyInBackground', True,
        title='Make the workers\' copy in the background',
        doc="The copy the workers move to when the document is quiet is made off\n"
            "the GUI thread: the wait for the log's thread and the blobs put out\n"
            "run on a thread of their own, only the commit and the snapshot here.\n"
            "Off: made whole on the GUI thread, as before."),
    ParamFloat('CopyDelaySeconds', 0.0,
        title="Testing: delay the workers' background copy (s)",
        doc="For testing: pauses the workers' background copy of the document part way through, "
            "for this many seconds, so a test can stop it while it is being made. Leave it at 0. "
            "The pause ends early when the copy is no longer wanted or the program closes. At "
            "most 30; 0 or less, no pause."),
    ParamInt('IdBlock', 16384,
        title='String id block per worker',
        doc="Size of the first block of string ids lent to each worker; it\n"
            "doubles at each further ask, up to 2^20. At least 16."),

    # Diagnostics
    ParamBool('KeepJob', False,
        title='Keep worker files on disk',
        doc="Keeps the worker pool's directories (document copies, logs,\n"
            "results) on disk when they would be deleted, for a look."),
    ParamBool('CrashLines', True,
        title='Add source lines to worker crashes',
        doc="For diagnosis: when a worker process crashes, add a second report to the crash log "
            "naming the program lines of each step of the crash. Leave it at its default. Off, "
            "only the first report is written, without line numbers."),
    ParamBool('SystemCrashReport', False,
        title='System crash report for workers',
        doc="A crashing worker or helper hands the crash on to the system (a\n"
            "macOS report, a core file, Windows Error Reporting) after writing\n"
            "its own report. Read as the process starts."),
    ParamBool('RelayLog', False,
        title='Relay worker log lines',
        doc="Workers also send their log messages to this process; warnings and\n"
            "errors are always sent. Sent to a worker with each setup."),
    ParamBool('NoteGuiUp', False,
        title="Testing: catch GuiUp checks in workers",
        doc="For testing: finds recompute code that checks FreeCAD.GuiUp inside a worker "
            "process. Leave it off. On, an object whose recompute reads it is recomputed in the "
            "main program instead of by a worker, with a warning in the report view. Read when a "
            "worker starts."),
    ParamFloat('DelayHelloSeconds', 0.0,
        title="Testing: delay a worker's start (s)",
        doc="For testing: each worker process waits this many seconds before saying it has "
            "started. Leave it at 0. Meanwhile the progress bar shows the worker as starting. At "
            "most 30; 0 or less, no delay. Read by each worker as it starts."),
    ParamFloat('DelayFirstReadySeconds', 0.0,
        title="Testing: delay a worker's first job (s)",
        doc="For testing: each worker process waits this many seconds before taking its first "
            "job. Leave it at 0. Work that waits for that worker is held up as long. At most 30; "
            "0 or less, no delay. Read by each worker as it starts."),
    ParamFloat('WeighStartSeconds', 0.0,
        title="Testing: assumed worker start time (s)",
        doc="For testing: replaces the measured worker start time when deciding to split a "
            "recompute. Leave it at 0. A split that needs a new worker is made only if it still "
            "saves the time of the 'Split recompute saving threshold' setting after this many "
            "seconds. 0 or less uses the measured time."),
    ParamString('PutInFault', '',
        title="Testing: object whose worker result fails",
        doc="For testing: a worker's result fails on purpose once the object of this name is "
            "taken in. Leave it empty. The recompute by workers is then counted as failed and "
            "that object is left to be recomputed. The value <older format> instead makes every "
            "worker result look like one from another version of the program."),
    ParamBool('SwitchOffFault', False,
        title="Testing: fail when workers are switched off",
        doc="For testing: turning off the 'Use worker processes' setting reports a made-up "
            "error. Leave it off. On, once each open document's workers are let go, the report "
            "view shows an error for that document as if the switch-off had failed."),
    ParamBool('MoveBesideJobs', False,
        title="Testing: refresh the workers' copy during a job",
        doc="For testing: lets the workers' copy of the document be brought up to date while a "
            "job is still running, instead of after it, so a test can switch the workers off "
            "while a copy is being made. Leave it off."),
]


def declare():
    params_utils.declare_begin(sys.modules[__name__])
    params_utils.declare_end(sys.modules[__name__])


def define():
    params_utils.define(sys.modules[__name__])
