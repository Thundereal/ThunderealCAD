# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2015 Jon Nordby <jononor@gmail.com>                     *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Lesser General Public License for more details.                   *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************


TOOLTIP = """
FreeCAD Path post-processor to output code for the Roland Modela MDX-## machines.

The machine speaks RML-1, specified in 'Roland RML-1 Programming Guidelines'
https://itp.nyu.edu/classes/cdp-spring2014/files/2014/09/RML1_Manual.pdf
http://altlab.org/d/content/m/pangelo/ideas/rml_command_guide_en_v100.pdf

The format has some overlap with HPGL:
https://en.wikipedia.org/wiki/HPGL
http://paulbourke.net/dataformats/hpgl/

Arcs are written as short straight lines. These have been compared with the
path of the job, not tried on a machine: try yours in the air first.
"""

import math
import Path.Post.Utils as PostUtils
from builtins import open as pyopen


# Entrypoint used by FreeCAD
def export(objectslist, filename, argstring):
    "Export objects as Roland Modela code."

    code = ""
    for obj in objectslist:
        code += convertobject(obj)

    if not filename == "-":
        gfile = pyopen(filename, "w")
        gfile.write(code)
        gfile.close()

    return code


def convertobject(obj):
    gcode = obj.Path.toGCode()
    gcode = parse(gcode)
    return gcode


def motoron():
    return ["!MC1;"]


def motoroff():
    return ["!MC0;"]


def home():
    return ["H;"]


def setjog():
    # "!PZ%d,%d;",iz_down,iz_up); // set z down, jog
    return ""


def addheader():
    return ["PA;PA;"]  # absolute positioning


def addfooter():
    return []


def mm2cord(mm):
    mm = float(mm)
    return int(40.0 * mm)


def feed(x=None, y=None, z=None, state=None):
    # an axis the command does not name stays where it is: a plunge is G1 Z
    if x is None and y is None and z is None:
        return []
    for axis, value in zip("XYZ", (x, y, z)):
        if value is not None:
            state[axis] = float(value)
    return ["Z%d,%d,%d;" % tuple(mm2cord(state[axis]) for axis in "XYZ")]


def jog(x=None, y=None, z=None, state=None):
    c = []
    if x is not None or y is not None:
        for axis, value in zip("XY", (x, y)):
            if value is not None:
                state[axis] = float(value)
        c.append("PU%d,%d;" % (mm2cord(state["X"]), mm2cord(state["Y"])))
    if z is not None:
        c.append("PU;")
        state["Z"] = float(z)

    return c


def arc(cmd, args, state):
    # no native support in RML/Modela, convert to linear line segments, each
    # within half of the machine's step (1/40 mm) of the arc. Not by
    # Path.Geom.edgeForCmd(): the edge does not tell which way it is cut
    x0, y0, z0 = state["X"], state["Y"], state["Z"]
    x, y, z = (float(args[k]) if args[k] else state[k] for k in "XYZ")
    i, j = (float(args[k] or 0) for k in "IJ")
    radius = math.hypot(i, j)
    if radius == 0:
        return feed(x, y, z, state)
    way = -1 if cmd == "G2" else 1
    first = math.atan2(-j, -i)
    turn = way * (math.atan2(y - y0 - j, x - x0 - i) - first) % (2 * math.pi)
    if math.hypot(x - x0, y - y0) < 1e-6:
        turn = 2 * math.pi  # ends where it starts: a full circle
    step = 2 * math.acos(max(0.0, 1 - 0.0125 / radius))
    count = max(1, math.ceil(turn / step))
    c = []
    for n in range(1, count):
        angle = first + way * turn * n / count
        c += feed(
            x0 + i + radius * math.cos(angle),
            y0 + j + radius * math.sin(angle),
            z0 + (z - z0) * n / count,
            state,
        )
    return c + feed(x, y, z, state)


def speed(xy=None, z=None, state=None):
    c = []
    if state is None:
        state = {}
    print(xy, z, state)
    if xy is not None:
        xy = float(xy)
        if xy > 0.0 and xy != state["XYspeed"]:
            c.append("VS%.1f;" % xy)
            state["XYspeed"] = xy
    if z is not None:
        z = float(z)
        if z > 0.0 and z != state["Zspeed"]:
            c.append("!VZ%.1f;" % z)
            state["Zspeed"] = z
    return c


def convertgcode(cmd, args, state):
    """Convert a single gcode command to equivalent Roland code"""
    if cmd == "G0":
        # jog
        return jog(args["X"], args["Y"], args["Z"], state)
    elif cmd == "G1":
        # linear feed
        c = []
        # feedrate
        c += speed(xy=args["F"], z=args["F"], state=state)
        # motion
        c += feed(args["X"], args["Y"], args["Z"], state)
        return c
    elif cmd == "G2" or cmd == "G3":
        # arc feed
        c = []
        # feedrate
        c += speed(xy=args["F"], state=state)
        # motion
        if args["I"] or args["J"]:
            c += arc(cmd, args, state)
        return c
    elif cmd == "G20":
        # inches mode
        raise ValueError("rml_post: Inches mode not supported")
    elif cmd == "G21":
        # millimeter mode
        return ""
    elif cmd == "G40":
        # tool compensation off
        return ""
    elif cmd == "G80":
        # cancel all cycles (drill normally)
        return "PU;"
    elif cmd == "G81":
        c = []
        # feedrate
        c += speed(z=args["F"], state=state)
        # motion
        c += jog(args["X"], args["Y"], state=state)
        c += feed(args["X"], args["Y"], args["Z"], state)
        return c
    elif cmd == "G90":
        # absolute mode?
        return ""
    elif cmd == "G98":
        # feedrate
        return ""
    else:
        raise NotImplementedError("rml_post: GCode command %s not understood" % (cmd,))


def parse(inputstring):
    "parse(inputstring): returns a parsed output string"

    state = {"X": 0.0, "Y": 0.0, "Z": 0.0, "XYspeed": -1.0, "Zspeed": -1.0}
    output = []

    # header
    output += addheader()
    output += motoron()

    output += speed(2.0, 1.0, state)  # defaults

    # respect clearance height?

    # treat the input line by line
    lines = inputstring.split("\n")
    for line in lines:
        line = line.split(";")[0]  # what follows is a note on the command
        if not line:
            continue
        parsed = PostUtils.stringsplit(line)
        command = parsed["command"]
        print("cmd", line)
        try:
            if command:
                code = convertgcode(command, parsed, state)
                if not isinstance(code, list):
                    code = [code]
                if len(code) and code[0]:
                    output += code
        except NotImplementedError as e:
            print(e)

    # footer
    output += motoroff()
    output += home()
    output += addfooter()

    return "\n".join(output)


# print (__name__ + " gcode postprocessor loaded.")
