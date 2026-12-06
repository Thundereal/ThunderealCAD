# Who owns a view's cosmetic elements

## 1. Deferred until after the release: cosmetic edges, vertices and centre lines leak (2026-12-06)

A view's three cosmetic lists -- `PropertyCosmeticEdgeList`,
`PropertyCosmeticVertexList`, `PropertyCenterLineList` -- hold raw pointers
and own nothing: `setValues()` stores the pointers it is given, `Copy()`
copies the pointers, and the destructor deletes nothing (the geometry format
list, `PropertyGeomFormatList`, does own its elements: it clones what it is
given and deletes what it held). Today an element is freed only by its own
removal (`removeCosmeticEdge`/`Vertex`/`CenterLine` delete it before handing
the rest back). Never freed: every element a document holds when the
document is closed or its view is deleted (the property's destructor), the
elements a list drops when it is replaced by an undo or redo (`Paste()`) or
by a Python assignment (`view.CosmeticEdges = [...]`, `setPyObject()`); the
transaction's copy that keeps the old pointers frees nothing either. Only the
close was measured; the rest is read in the code. Measured on Linux, a
drawing of one view with 100 elements of one kind, opened and closed six
times after two warm-up rounds, heap left per open+close (two runs each):
no elements 1.0-1.7 KB; 100 cosmetic edges 143.7 KB (about 1.4 KB an edge);
100 cosmetic vertices 46.9-47.3 KB (about 0.46 KB a vertex); 100 centre
lines 179.5-179.6 KB (about 1.8 KB a line). Nothing is lost per recompute or
per paint -- neither replaces a list -- so a session loses this per document
open and close, per undo or redo over a cosmetic change, and per Python
assignment of a list: a drawing with a few dozen cosmetic elements reopened
ten times in a session leaves a few hundred KB. The cure is an ownership
change: the lists keep the pointers they already hold and free only what a
new value drops (pointer identity then survives an add and a remove), undo's
copy deep-copies, and the three task dialogs that keep a pointer to the
element they edit (`TaskCosmeticLine`, `TaskCosmeticCircle` and
`TaskCenterLine`, whose controls write the element in place) keep its tag
and fetch it again at each use. Clone-all, as the format list does, was
rejected for this release: every add, removal, undo and Python assignment
would free the element under those dialogs and under every Python object a
script holds. Since 2026-12-06 an element invalidates its own Python object
as it goes (`releasePythonTwin`), so a script that kept one after its removal
gets `ReferenceError` instead of reading freed memory.

Also seen, not changed: a cosmetic vertex and the first cosmetic edge made
in a process carried the same tag. Each of `CosmeticEdge`, `CosmeticVertex`,
`CenterLine`, `GeomFormat` and `BaseGeom` seeds its own static generator with
`std::time(nullptr)`, in seconds: two of them first used in the same second
make the same sequence of tags, and two processes whose first tags are made
in the same second do too. The comparisons of tags found in the tree
(`CosmeticExtension.cpp`, `DrawViewPart.cpp`) look within one list of one
view, so no harm is known; two views or documents made in parallel runs can
carry the same tags. The same holds across sessions: two sessions started in
the same second give the same first tags, so two documents made by them carry
colliding tags. Harmless while tags are compared only within one view's list;
anything that later matches cosmetic tags across views or documents must not
assume they are unique.
