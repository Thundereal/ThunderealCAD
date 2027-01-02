# SPDX-License-Identifier: LGPL-2.1-or-later
"""A browser's Realistic has no lamp at the eye, as the desktop's has none (register 1729).

A served view sends the page none of the program's own lights, and the page's renderer puts
a lamp of its own at the eye in their place. Classic needs it. Realistic is lit by the room,
the scene light and a document's lights alone; on the desktop the lamps that go with the
camera are left out of it, and in a browser this one was not: a metal plate seen straight on
was pure white.

The sphere and the box of serve-matcap-browser.py are served, and the page sets the view:

  room     Realistic, lit by the room alone: the parts are seen;
  nothing  the same with the room's light at 0: the parts are black;
  classic  Classic: the lamp is there, and no part is black.

Told by the canvas's dark pixels (scripts/matcap-drive.js): the toolbars over it are dark in
all three, so the phases are compared with each other.

Needs the built viewer, node, PUPPETEER_PATH and CHROME; skips without any of them.
"""
import importlib.util
import json
import os

from PySide import QtCore

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "serve_matcap_browser", os.path.join(HERE, "serve-matcap-browser.py")
)
serve = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(serve)
serve.DOC = "ServeEyeLampBrowser"
PHASES = {
    "room": [
        ["Render_PBR", True],
        ["Render_Light", False],
        ["Render_PBREnvBackground", False],
        ["Render_PBREnvIntensity", 1.0],
    ],
    "nothing": [["Render_PBREnvIntensity", 0.0]],
    "classic": [["Render_PBR", False]],
}
os.environ["MATCAP_SETS"] = json.dumps(PHASES)
PARTS = 20000  # pixels of the canvas the two parts cover at the least


def verify():
    run = serve.state["run"]
    out = run.result()
    if run.error or out.get("error"):
        serve.check("the browser run", False, run.error or out.get("error"))
        serve.note(run.tail(25))
    serve.check("the whole scene arrives", out.get("fullScene") is True, out.get("draws"))
    replies = [r for phase in out.get("replies", {}).values() for r in phase]
    serve.check(
        "the page sets the view, each setting taken",
        len(replies) == sum(map(len, PHASES.values()))
        and all(r and '"ok":true' in r for r in replies),
        [r and r[:80] for r in replies],
    )
    dark = {name: out.get(name, {}).get("dark", -1) for name in PHASES}
    serve.check(
        "Realistic with nothing to light it is black: no lamp at the eye",
        min(dark.values()) >= 0 and dark["nothing"] - dark["room"] > PARTS,
        dark,
    )
    serve.check(
        "Classic has its lamp",
        min(dark.values()) >= 0 and dark["nothing"] - dark["classic"] > PARTS,
        dark,
    )
    serve.finish()


serve.verify = verify
QtCore.QTimer.singleShot(1500, serve.build)
