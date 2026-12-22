# Aborting a drag

The user, 2026-12-09: "I want to drag abort behavior to be uniform across
the app as much as possible."

This page is the rule, the one class that carries it (`Gui::DragAbort`,
`src/Gui/DragAbort.{h,cpp}`), how a drag adopts it, and the table of drags
that have. Each session that adopts a drag adds its row to sec 6.

## 1. The rule

While a mouse drag is in progress, **Esc** or a press of **any other mouse
button** aborts it:

1. The dragged thing is back exactly as at the press: every live write put
   back, any transaction the drag opened aborted, nothing in the undo list,
   no new recompute mark, no deferred commit left armed -- and it is
   **drawn** as at the press, not only stored so. A put-back that restores
   the data and leaves the picture where the drag left it is not an abort.
2. The drag is over: further moves and the original button's release do
   nothing.
3. The aborting input does nothing else: no leaving the edit, no closing a
   task panel, no cancelling a placing mode, no clearing the selection, no
   shortcut, no context menu, no pan.
4. A normal release commits as it always did.

## 2. The exceptions

- **Navigation-style button combinations.** Where another button is part
  of the gesture (a view's orbit/pan/zoom chords), only Esc aborts:
  `otherButtonsAbort = false`.
- **Polygon and lasso clicks** are not drags: each click is a step, and the
  tool's own Esc ends it.
- **TechDraw's Dimension tool** (`TechDraw_Dimension`, register 541) is
  move-then-click, not press-drag-release: picks are clicks, the preview
  follows the mouse with no button held, a click on empty paper places it.
  Nothing is registered. Its own keys end it, with nothing left of the
  preview and no step: Esc and Ctrl+Z end it. The right button opens its
  menu (register 924), as do the menu key, a finger held on the page and
  Python's `showMenuAt()`: each dimension the picks make by name, Next
  Dimension Type, Place Dimension Here, Take Back Last Pick, Clear Picks,
  Exit Tool, and the page's own menu below. So the tool needs no keyboard.
  Every page tool has this menu: `TechDrawHandler::fillMenu()` gives Exit,
  and a tool adds what it can do at that moment. The right button dragged is
  the navigation's and opens none; a press beside the open menu closes it and
  is no click of the tool. A page tool claims its keys
  (`TechDrawHandler::takesKey()`) before any shortcut: Esc, and the key of
  the `TechDraw_NextToolMode` command (M unless rebound), which reaches it
  even though "M, M" is a shortcut. It also ends, the same way, when the
  user goes into another view -- the keyboard or a press into another page,
  a 3D view, another split cell -- when its page is put away (another tab,
  a split cell switched to another page), and with its page's window when
  the page or its document closes (register 577): a tool left running on a
  page out of sight took the next page's picks out of the selection. The
  main window brought forward over a page in a window of its own, for a
  click in the tree, does not end it -- nor does the keyboard Qt puts back
  in that window as it becomes the active one (`Qt::ActiveWindowFocusReason`),
  though it lands in the main window's 3D view when that had it last: that
  move is the system's, not the user's (722). The keyboard is judged by the
  `FocusIn` event, which carries its reason, in the page's application-wide
  event filter, not by `QApplication::focusChanged`, which carries none.
  `GuiTdSmartDimension`, `GuiTdDimensionToolPageSwitch`, `GuiTdToolMenu`.
- **Qt-native drags** (`QDrag`, drag and drop between widgets, a dock or a
  splitter dragged) stay Qt's: Qt already cancels them on Esc.

## 3. The class

```cpp
m_dragToken = Gui::DragAbort::begin({Qt::LeftButton,   // the drag's button
                                     true,             // other buttons abort
                                     [this] { putBack(); },
                                     "Move section line",
                                     this});           // the owner
...
Gui::DragAbort::end(m_dragToken);                      // at the release
```

- `begin()` registers the drag when it has begun (at its first move past
  the start distance, not at the press: a click is not a drag). It returns
  a token, 0 when nothing was registered.
- `end(token)` at the release, after committing. It is idempotent and a
  no-op for a token that is not the registered drag's, so the end and the
  abort path can both call it.
- `abort()` puts the thing back as at the press, data and picture, ends the
  owner's drag state without committing, and for a `QGraphicsItem` lets go
  of the scene's mouse grabber. It is called once.

While a drag is registered, an event filter on the application:

- accepts and takes Esc's `ShortcutOverride` (no Esc shortcut fires), runs
  `abort()` on the Esc key press, and takes its auto-repeats and release --
  whichever widget has the focus;
- runs `abort()` on the press of any button but the drag's own, where
  `otherButtonsAbort`, and takes the press.

After an abort, until no mouse button is held, it takes every mouse event,
wheel event, double click, context menu and Esc, for any widget: the rest
of the gesture does nothing. A context menu that arrives with the last
release (Windows sends it then) is taken too; then the filter goes. With no
drag registered there is no filter at all.

One drag at a time: a `begin()` while another drag is registered aborts that
one first. A registration whose owner is destroyed ends with it, `abort()`
not called. A drag is aborted when the application goes inactive -- its
button's release would not be seen.

Mouse and wheel events are judged and taken only on their way to a widget,
never at the window (`QWidgetWindow`) they come through first. The window
keeps Qt's own record of the gesture -- which widget took the press, the
implicit grab -- and updates it before handing the event on; taken there,
the record outlived the aborted gesture and the next right click's context
menu went to the dragged widget, which opened none (found 2026-12-09 with
every navigation style, after a Sketcher label drag abort:
`tests/gui/drag-abort-navigation.py`).

The buttons held are tracked from the events the filter sees, not
`QGuiApplication::mouseButtons()`, which synthetic events (tests) do not
reach.

Tests: `tests/src/Gui/DragAbort.cpp` (`DragAbort_tests_run`).

## 4. Who takes Esc first

Several application-level handlers take a plain Esc:

- dwin's Esc question while a recompute is with the workers
  (`WorkerRecomputeGui.cpp`, an application filter installed while such a
  recompute runs);
- the status bar message when a plain Esc ends nothing in an edit
  (`Gui::EscapeEndsEditNotice`, offered from a task page's key handler and
  from the 3D view's event callback; an in-view notice until 338);
- a task dialog's Esc, the Esc shortcuts, a tool's own cancel.

**A drag's Esc goes first, before all of them.** An Esc during a drag means
"not this drag"; letting it also ask about a recompute, explain the edit
key, end a tool or close a panel is rule 3 broken. How the order holds:

- Qt asks the application filter installed last first. `DragAbort` installs
  its filter at `begin()`, so it is ahead of every filter installed before
  the drag.
- Esc always arrives as a `ShortcutOverride` before its key press. On that
  override `DragAbort` installs its filter again, which moves it to the
  front, so it is first for the key press even ahead of a filter installed
  during the drag. The gtest `aDragsEscGoesFirstBeforeAFilterInstalledDuringIt`
  holds this.
- The key press is taken: what is offered downstream of its delivery -- the
  task page's handler, the view's event callback, so the edit-key notice --
  never sees it.
- The worker question's filter also stands down while a mouse button is
  held. That is a second guard for real input, not the order: a synthetic
  drag holds no button in `QGuiApplication`.

A new application-wide Esc handler needs nothing more than to be one: the
order above puts the drag first whatever it is. One that must know can ask
`Gui::DragAbort::watching()`.

## 5. Adopting a drag

For each drag:

1. Find where it writes. A drag that writes only at the release needs to
   restore only what it draws; one that writes on every move must either
   batch the moves into one transaction it aborts, or put each value back.
2. Register at the drag's start, `end()` at its release, and give `abort()`
   that puts back the data **and the picture** (item positions, a path
   recomputed from restored data, a highlight's shape).
3. A fail-first GUI test with four gestures, each followed by more moves and
   the original button's release: Esc, the right button (with the context
   menu a press brings), the middle button (which would pan); and a normal
   release that commits. After each abort it checks the data, the undo list,
   the recompute count, **the scene positions of what was dragged**, and
   that nothing else happened (no pan, no menu, no shortcut).

## 6. The drags that abort

| Row | Drag | Abort puts back | Test | Since |
|---|---|---|---|---|
| 1-3 | TechDraw view (`QGIView`): a part view, an annotation and the other page views, every selected view moved with it, a projection group's view | the drag's "Drag view" step aborted, which takes back the X/Y its moves wrote; every moved view drawn where it was at the press -- also when the drag had snapped it into line with another view (540: the press place, not the snapped one); a recompute mark the drag alone made purged (one there before the press stays) and the document's modified flag as at the press | `GuiTdViewDragAbort`, `GuiTdSnapViews` | td-view-drag-named-step; snapping td-snap-views-dims |
| dimension text | TechDraw dimension's text (`QGIDatumLabel`), snapped or not | the text's place as at the press (the snapped place too), the dimension drawn with it; nothing is written before the release, which writes X/Y as one "Drag Dimension" step | `GuiTdSnapDims`, `GuiTdAreaDimension` | snapping td-snap-views-dims (540) |
| 7 | TechDraw section line, dragged along its normal (`QGISectionLine`) | the line's place; nothing is written before the release | `GuiTechDrawDragAbortDecorations` | this branch |
| 8 | TechDraw section line change point mark, turning the line (`QGISectionLine`) | the change points and the drawn line and marks as at the press | `GuiTechDrawDragAbortDecorations` | this branch |
| 10 | TechDraw detail highlight, moving the anchor (`QGIHighlight`) | the circle's place; nothing is written before the release | `GuiTechDrawDragAbortDecorations` | this branch |
| section symbol | TechDraw section line's symbol (`QGISectionLine`) | the symbol's place and offsets as stored; the offsets are written once, at a release after a move, as one "Move section symbol" step | `GuiTdDecorationDragOneStep` | td-decoration-drag-one-step |
| detail letter | TechDraw detail highlight's reference letter (`QGIHighlight`) | the letter's place, angle and offset as stored; written once, at a release after a move, as one "Move detail view reference" step | `GuiTdDecorationDragOneStep` | td-decoration-drag-one-step |
| area leader end | TechDraw area dimension's leader end, the square shown while the dimension is selected (`QGIAreaLeaderHandle`) | the end's place, UseAreaLeaderPoint and AreaLeaderPoint as stored; written once, at a release after a move, as one "Move area leader point" step; let go of off the face, it stays at the last point on it | `GuiTdAreaDimension` | td-area-dimension |
| Sketcher label | Sketcher constraint label or icon (`ViewProviderSketch`, `STATUS_SKETCH_DragConstraint`) | every dragged constraint's label: the "Drag Constraint" step its moves wrote is aborted, the labels put back from a press snapshot when that took nothing back (undo off), the recompute mark purged if the drag made it, the sketch redrawn | `GuiSketchLabelDragAbort` | sketch-label-drag-abort |
| tree drag | an object dragged in the tree, by the mouse (`TreeWidget::startDrag`, the tree's own drag: an application filter, the drop made at the left release -- not a Qt drag, so not sec 2's exception) | nothing: nothing is written before the drop; the abort ends the drag (filter, cursor, reorder mark, auto-scroll) and DragAbort takes the rest of the gesture, so the left release neither drops nor selects and the right press brings no context menu | `GuiTreeDragAbort` | tree-drag-abort |

The section line's symbols and the highlight's reference letter wrote
their offsets on every move, a step per move (register 330); they now write
once, at the release, so they abort as the others do.

A drag started by Std_TreeDrag (`TreeWidget::startDragging`) holds no
button: the object follows the pointer and a click drops it. It is a click
mode, as sec 2's polygon clicks are, and keeps the tree's own Esc.

A TechDraw leader is not dragged by a press on it (`QGILeaderLine` takes
the press as a plain item), so it has no drag to abort.

TechDraw rows still to come here: 5, 6, 9, 11 (per-move writes, to be made one transaction aborted on
abort), 12, 13-14 (Esc restores the page view); row 4 is to be confirmed
dead code. Other workbenches' rows are added by their sessions.
