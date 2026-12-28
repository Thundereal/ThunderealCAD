# Offsetting several outlines in 2D

What `Part::Offset2D`, a `SubShapeBinder`'s Offset of a flat face and
`Shape.makeOffset2D()` do with more than one outline at once: those of a
compound with Intersection on, and the outline and the holes of one face,
whatever Intersection is (register 1326).

## The rule

A positive offset grows the region the outlines bound, a negative one shrinks
it. Which way an outline was drawn does not matter; where it lies does:

- an outline that lies in no other grows by a positive offset;
- one that lies in it is a hole, and shrinks by the same offset;
- one that lies in the hole is an outline again, and so on inwards.

Where two results meet they are one outline: outlines that grow into one
another, holes in a plate that shrinks, a hole that reaches the plate's edge.
What has no room left goes, and its holes with it; the report view says how many
of the outlines and holes left nothing.

An open wire becomes a closed outline round itself. It adds to what grows, and
is cut out of what shrinks round it. With an open result asked for (Mode Skin,
`openResult=True`) it stays an open wire beside the others, and is not joined to
them, also where it crosses them.

One outline by itself is offset as it always was.

![Three offsets by the older rule and by the present one](pictures/Offset2D/older-and-present.png)

*Drawn dashed; the results of the program, on the left with `_OffsetRule` -1, on
the right with 1.*

## How it is made

`MakeOffsetWires` (`src/Mod/Part/App/MakeOffsetWires.h`) gives each wire to
OCCT's offset by itself, and then joins, by a flat boolean, only the sets of
results that touch or lie in one another otherwise than the wires do.

OCCT's own offset of several wires (`BRepOffsetAPI_MakeOffset` with more than one
`AddWire()`) is not used. It goes by the way each wire runs. And wires that move
into the space between them it takes as holes of one endless face, whose medial
axis it computes jointly; that is unsound also where each wire runs as it should.
In random layouts of two to four outlines, OCCT alone, 59 of 400 with an ellipse
among them ended the program and 62 of 400 with a closed spline; of 5600 made of
lines and arcs none did, 45 were not made and 213 were joined wrongly. The model
is `local10_joint_offset_2d.cpp` of the OCCT fork's `tests/fork/occ-issues`.

Each join is asked, at points on both sides of every edge that went into it,
whether it has there what it should. OCCT's boolean may miss crossings of curves
that nearly touch, and says nothing. It is tried again with a tolerance of up to
0.001, and then the offset fails: "the offsets that meet cannot be joined".

Judged by distances alone -- a point is in the result where it is nearer to the
region than the offset, or deeper in it -- of 2541 random layouts of lines, arcs,
circles, ellipses and splines, holes in them, either way drawn, 2537 were right,
none was wrong, and 4 failed so, each with an ellipse whose offset nearly touches
another's.

## Files from before

A file may hold a result of which some outlines grew as others shrank, and
other objects may be built on it. Opening it computes nothing. The hidden
property `_OffsetRule` says how the object goes on (`Offset2DRule`):

| `_OffsetRule` | |
|---|---|
| 1 | each outline by itself, as above: every object made now |
| 0 | a file that has none. At the next recompute with several outlines it is made both ways. The same sizes, order and element names: 1 from then on. Other sizes: -1. The same sizes but another order or other names: nothing is wrong, and what is built on the elements would lose them, so it is as it was, and nothing is said |
| -1 | the older way, which still follows its source. Where that has but one outline left, 0 |

An object at -1 is not in error. It says, once at each recompute in the report
view and in its tip in the tree: "Made by an older rule: some outlines grew and
others shrank. Change an offset setting to have it made anew." Setting any of
its offset settings makes it 1, also to the value it has: OK in its panel is
enough. That is in the change's own undo step. A value computed by an expression
is not set by anyone, and changes nothing.

The older way is not taken where it might end the program: where an outline has
an edge that is neither a line nor of a circle, or a closed outline lies beside
an open wire and an open result is asked for. There the new way is taken at
once, the report view says so, and the object is at 1 from then on, also one
that was at -1. (A binder of several faces stays at -1 as long as one of them is
made the older way.)

PartDesign's own offsets of a profile (Fit, Inner tolerance) call the same
function without the new way: `TopoShape::makEOffset2D()` takes it only where it
is given an `EachWire`.

## Limits

- Edges of an offset of several outlines have no mapped names, only vertices do,
  by the older way and by this one: what is built on such an edge finds it by its
  number.
- An outline that shrinks to almost nothing is as OCCT's offset of one wire makes
  it, which for ellipses and splines may be a ragged one.

Tests: `parttests/Offset2DTest.py`, `tests/gui/offset-2d-older-rule.py`.
