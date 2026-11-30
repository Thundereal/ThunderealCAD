# SPDX-License-Identifier: LGPL-2.1-or-later

"""The Fluid tests. Importing any of them makes the worker guard strict for
a run's thread."""

import os

# A run prepares and runs its session on a thread of its own (Study::start),
# under the parameter guard's scope "FluidRun" (Base ParameterWorkerScope). A
# parameter read or written from there throws in these tests, rather than
# being only logged: the parameters are the main thread's, and the suite keeps
# the property now that it holds. FluidRun JOINS the list, whoever set it
# first -- one process runs every module's tests under -t 0, and TechDraw's
# name their own launchers the same way. Left alone: "1" (every launcher is
# strict already) and a variable set empty (strictness turned off by hand).
_strict = os.environ.get("FC_PARAM_WORKER_STRICT")
if _strict is None or _strict not in ("", "1"):
    _names = [n for n in (_strict or "").split(",") if n]
    os.environ["FC_PARAM_WORKER_STRICT"] = ",".join(
        _names + [n for n in ("FluidRun",) if n not in _names]
    )
