"""task-panel-fits-280.py in the Light look, which has wide frames round a field and a choice:
the panels whose numbers and choices these left no room for (register 1116).
Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""
import os

os.environ["FITS280_LOOK"] = "Light"
_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "task-panel-fits-280.py")
with open(_PATH, encoding="utf-8") as _file:
    exec(compile(_file.read(), _PATH, "exec"), globals())
