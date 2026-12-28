"""Part's 2D offset of a closed spline beside other wires fails or ends the program (1326)

A closed spline and a rectangle, then with a circle too, as one compound:
makeOffset2D(+-2, intersection=True). On 0faee070cf the shrinking ones are right, the pair
grown gives an error, and the three grown ended the program on Linux: a SIGSEGV that Part
turns into an exception (Base::SignalException) inside an OCCT function that may not throw,
"terminate called after throwing an instance of 'std::runtime_error'". The spline alone is
right both ways.

Not a row of any suite, for it may end the program. Run by hand, a fresh profile:
  FreeCADCmd tests/manual/part-offset2d-spline.py
"""
import FreeCAD
import Part

V = FreeCAD.Vector


def spline(x):
    s = Part.BSplineCurve()
    s.interpolate([V(x, 10, 0), V(x + 12, 2, 0), V(x + 24, 10, 0), V(x + 12, 18, 0)],
                  PeriodicFlag=True)
    s.reverse()
    return Part.Wire(s.toShape())


def main():
    at = [V(120, 0, 0), V(150, 0, 0), V(150, 20, 0), V(120, 20, 0)]
    rectangle = Part.Wire([Part.makeLine(at[i], at[(i + 1) % 4]) for i in range(4)])
    back = rectangle.copy()
    back.reverse()
    circle = Part.Wire(Part.Circle(V(68, 10, 0), V(0, 0, -1), 8).toShape())
    for name, wires in (("the spline alone", [spline(0)]),
                        ("a spline and a rectangle", [spline(0), back]),
                        ("a spline, a circle and a rectangle", [spline(0), circle, back])):
        for by in (-2, 2):
            print("RESULT %s, %+d ..." % (name, by), flush=True)
            try:
                got = Part.makeCompound(wires).makeOffset2D(by, 0, False, False, True)
                print("RESULT   widths %s" % [round(w.BoundBox.XLength, 1) for w in got.Wires],
                      flush=True)
            except Exception as err:
                print("RESULT   error: %s" % str(err)[:100], flush=True)
    print("RESULT the program is still there", flush=True)


main()
