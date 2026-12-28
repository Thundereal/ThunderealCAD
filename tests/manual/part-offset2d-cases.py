"""Part's 2D offset of several closed wires at once goes by the way each runs (register 1326)

Two and three of a rectangle, a circle, a slot and a small circle side by side, each drawn
counterclockwise or clockwise ("-"), as one compound: makeOffset2D(+-2, intersection=True).
All should grow, or all shrink. On 0faee070cf 168 of the 240 do not: some grow as others
shrink, or are lost. Each wire alone is right (tried first). Reversing the wire is enough to
have a rectangle or a slot run the other way, but not a circle or any wire of one edge: there
the curve itself has to be reversed. With that done to those that run against the first
("aligned"), all 240 are right.

Not a row of any suite. Run by hand with the console program, a fresh profile:
  FreeCADCmd tests/manual/part-offset2d-cases.py
The closed spline, which can end the program, is part-offset2d-spline.py.
"""
import itertools

import FreeCAD
import Part

V = FreeCAD.Vector


def rectangle(x, back):
    at = [V(x, 0, 0), V(x + 30, 0, 0), V(x + 30, 20, 0), V(x, 20, 0)]
    if back:
        at.reverse()
    return Part.Wire([Part.makeLine(at[i], at[(i + 1) % 4]) for i in range(4)])


def circle(radius):
    def make(x, back):
        c = Part.Circle(V(x + radius, 10, 0), V(0, 0, -1 if back else 1), radius)
        return Part.Wire(c.toShape())
    return make


def slot(x, back):
    a, b, c, d = V(x + 5, 0, 0), V(x + 25, 0, 0), V(x + 25, 10, 0), V(x + 5, 10, 0)
    right, left = V(x + 30, 5, 0), V(x, 5, 0)
    if back:
        return Part.Wire([Part.makeLine(d, c), Part.Arc(c, right, b).toShape(),
                          Part.makeLine(b, a), Part.Arc(a, left, d).toShape()])
    return Part.Wire([Part.makeLine(a, b), Part.Arc(b, right, c).toShape(),
                      Part.makeLine(c, d), Part.Arc(d, left, a).toShape()])


KINDS = (("rectangle", rectangle, 30), ("circle", circle(8), 16), ("slot", slot, 30),
         ("small circle", circle(5), 10))


def turned(wire):
    """The wire run the other way round, for the offset too"""
    if len(wire.Edges) == 1:
        curve = wire.Edges[0].Curve.copy()
        curve.reverse()
        return Part.Wire(curve.toShape())
    wire = wire.copy()
    wire.reverse()
    return wire


def widths(shape, by):
    """The wires' widths after an offset, from left to right"""
    try:
        got = shape.makeOffset2D(by, 0, False, False, True)
    except Exception as err:
        return str(err)[:60]
    boxes = sorted((w.BoundBox for w in got.Wires), key=lambda b: b.Center.x)
    return [round(b.XLength, 2) for b in boxes]


def right(got, drawn):
    grown, shrunk = [w + 4 for w in drawn], [w - 4 for w in drawn]
    return got in ([grown, shrunk], [shrunk, grown])


def main():
    for name, make, width in KINDS:
        for back in (False, True):
            got = [widths(make(0, back), by) for by in (2, -2)]
            print("alone %s%s: %s" % (name, " -" if back else "",
                                      "right" if right(got, [width]) else got))
    count, wrong, aligned = 0, [], []
    for n in (2, 3):
        for kinds in itertools.permutations(KINDS, n):
            for backs in itertools.product((False, True), repeat=n):
                count += 1
                drawn = [width for _name, _make, width in kinds]
                wires = [make(60 * i, back)
                         for i, ((_n, make, _w), back) in enumerate(zip(kinds, backs))]
                name = " + ".join(k[0] + (" -" if b else "") for k, b in zip(kinds, backs))
                got = [widths(Part.makeCompound(wires), by) for by in (2, -2)]
                if not right(got, drawn):
                    wrong.append((name, got))
                wires = [w if back == backs[0] else turned(w) for w, back in zip(wires, backs)]
                got = [widths(Part.makeCompound(wires), by) for by in (2, -2)]
                if not right(got, drawn):
                    aligned.append((name, got))
    for name, got in wrong[:12]:
        print("WRONG %s: +2 %s, -2 %s" % (name, got[0], got[1]))
    print("RESULT as drawn: %d of %d wrong; aligned first: %d wrong"
          % (len(wrong), count, len(aligned)))


main()
