"""task-panel-fits-280.py for what a panel shows later: with another kind chosen, on another
of its tabs or with a box checked it can be made 280 px wide as well, in the Classic look
(register 1116).
Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""
import os

os.environ["FITS280_LOOK"] = "Classic"
os.environ["FITS280_CHOICES"] = "1"
_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "task-panel-fits-280.py")
with open(_PATH, encoding="utf-8") as _file:
    exec(compile(_file.read(), _PATH, "exec"), globals())
