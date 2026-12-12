# Icon colour mapping (BitmapFactory)

Some icons are drawn with colours substituted: the SVG is read as text, the
colours a caller names are replaced, and the result is rendered. This note
says what is substituted, who asks for it, and what the change of
2026-12-12 (register 438) did to each.

## What is mapped

`BitmapFactoryInst::pixmapFromSvg(name, size, colorMapping)` and
`setIconColorMapping` (an icon drawn recoloured everywhere, e.g. the
Sketcher's tools in teal while a 3D sketch is in edit) use one helper,
`mapSvgColors` in `src/Gui/BitmapFactory.cpp`: every colour written as
`#rrggbb` -- in an attribute (`stroke="#ffffff"`) or in a style
(`stroke:#ffffff;`), in either case, not followed by more hex digits --
whose value is a key of the map is replaced by its value, in one pass (so a
map that swaps two colours swaps them). Short forms (`#fff`), named colours
and `rgb()` are not mapped.

Until 610692ccb5 `pixmapFromSvg` replaced only the style form, lower case
and closed by `;` (`:#ffffff;`), one key after the other. Upstream FreeCAD
replaces `#rrggbb` wherever it is written. The status bar hints' mouse
pictures (upstream's, `src/Gui/Icons/user-input/`) are white in attributes
and recoloured to the bar's text colour by `InputHintWidget`, so with the
old form they were drawn white on a light bar.

## The callers with a map, and what the change did to them

Compared on 2026-12-12 (all files at gui-hint-icons 610692ccb5):

| Caller | Icons | Map |
|---|---|---|
| `InputHintWidget` | the 12 `user-input/mouse*.svg` | white -> the bar's text colour |
| `Tree.cpp` drag feedback | the 7 `TreeDrag*.svg` | black -> `#fefefe`, white -> black |
| PartDesign tip overlay, tip arrow | `PartDesign_Overlay.svg`, `PartDesign_TipArrow.svg` | white, `#f0f0f0` -> the tip colours |
| PartDesign wrap overlay | `PartDesign_Wrap_Overlay.svg` | `#ffcc20` -> the state colour |
| Sketcher constraint cursor | `Sketcher_Crosshair.svg` | white -> the crosshair colour |
| `ToolHandler::setCrosshairCursor` | the tool cursors: 57 SVGs named `*Pointer*`, `*Crosshair*` or `*Cursor*` -- every `Sketcher_Pointer_*` name in the code among them, `Sketcher_Crosshair` too, and a few that are no tool's cursor (a superset) | white -> the crosshair colour |

79 distinct files. No caller passes a map from Python. Result: **only the
12 hint icons draw differently.** In the other 67, the old and the new
substitution give the same text for 13 (the tip arrow, the wrap overlay,
11 cursors with the crosshair among them) and different text for 54 (the
7 tree icons, the tip overlay, 46 cursors); rendered, those 54 differ in
0 pixels. The colours only the new form reaches in them are all
Inkscape's `sodipodi:namedview pagecolor`, an editor setting that is
never drawn; the colours they draw are written in the style form, which
both forms map.

How it was compared: each file was put through the old substitution and
the new one, exactly as the code does them, with the caller's map (the
cursors with a red crosshair colour and with the default white). Equal
texts cannot draw differently. Each file whose texts differed was rendered
both ways with Qt's SVG renderer at the size its caller asks (32 px for
the tree's, 64 px otherwise) and compared pixel by pixel. Controls: a hint
icon differs by 1222 pixels between the two forms, and a Sketcher cursor
draws 451 pixels of which the red map recolours 192 -- the renders are real
and the substitution reaches them.

The hint icons' visibility on a light and a dark bar is a test,
`tests/gui/gui-hint-icons.py` (`GuiHintIcons`).
