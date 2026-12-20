# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************
'''Auto code generator for parameters in Preferences/Mod/TechDraw
'''
import sys
from os import sys, path

# import Tools/params_utils.py
sys.path.append(path.join(path.dirname(path.dirname(path.dirname(path.dirname(path.abspath(__file__))))), 'Tools'))
import params_utils

from params_utils import ParamBool, ParamInt, ParamFloat, ParamString, ParamHex, ParamColor

NameSpace = 'TechDraw'
ClassName = 'TechDrawParams'
ParamPath = 'User parameter:BaseApp/Preferences/Mod/TechDraw'
ClassDoc = 'Convenient class to obtain the settings of TechDraw'

# TechDraw reads its settings through the hand-written accessors of
# App/Preferences.cpp and Gui/PreferencesGui.cpp, and at a good many places
# straight from the groups, each with a default of its own. The defaults
# are here; the accessors and the direct reads take them from this class.
#
# First the sub-group General. Where its readers and its preference page
# disagreed, the default here is the READER's -- what the program does
# while the key is not stored -- and the page was changed to show it:
# NewFaceFinder, VertexScale, TemplateDotSize.
#
# Not listed: CoarseView, which is read and never written (the page stores
# HLR/UsePolygon); ReportProgress,
# which nothing reads.
Params = [
    ParamBool('AllowPageOverride', True, subpath='General',
        title = "Allow Page Override",
        doc = "When updating of drawings is switched off globally, let a page\n"
              "whose Keep Updated property is on update anyway. Read each time a\n"
              "page decides whether to update."),
    ParamBool('AutoDist', True, subpath='General',
        title = "Auto Dist",
        doc = "New projection groups position their secondary views\n"
              "automatically. Applies to groups created afterwards; each group\n"
              "has its own AutoDistribute property."),
    ParamFloat('DefaultScale', 1.0, subpath='General',
        title = "Default Scale",
        doc = "Scale of a new drawing page. Applies to pages created afterwards."),
    ParamInt('DefaultScaleType', 0, subpath='General',
        title = "Default Scale Type",
        doc = "Scale type of a new view: 0 Page (follow the page scale), 1\n"
              "Automatic (fit the page), 2 Custom. Applies to views created\n"
              "afterwards."),
    ParamFloat('DefaultViewScale', 1.0, subpath='General',
        title = "Default View Scale",
        doc = "Scale of a new view whose scale type is Custom. Applies to views\n"
              "created afterwards."),
    ParamBool('DrawFaceEdges', False, subpath='General',
        title = "Draw Face Edges",
        doc = "Draw the outline of each detected face in addition to its fill.\n"
              "Takes effect when a view is redrawn."),
    ParamFloat('EdgePickRadius', 5.0, subpath='General',
        title = "Edge pick radius (px)",
        doc = "How far from an edge or a vertex of a drawing page, in screen "
              "pixels, the pointer still highlights and picks it. The same at any "
              "zoom: zoom in to tell apart edges that lie close together on the "
              "paper. Larger makes edges and vertices easier to hit but may catch a "
              "neighbouring one; 5 matches the 3D view's pick radius. Range 1 to "
              "50. Applies to pages drawn afterwards. Replaces Edge Fuzz, which "
              "was a width on the paper: a stored Edge Fuzz is converted once."),
    ParamBool('FixColorAlphaOnLoad', True, subpath='General',
        title = "Fix Color Alpha On Load",
        doc = "When opening a document, read colours stored with zero opacity as\n"
              "opaque; older files saved an unused transparency of 0. Applies to\n"
              "documents opened afterwards."),
    ParamFloat('FocusDistance', 100.0, subpath='General',
        title = "Focus Distance",
        doc = "Focus distance of a new perspective view. Applies to views created\n"
              "afterwards."),
    ParamBool('GlobalUpdateDrawings', True, subpath='General',
        title = "Global Update Drawings",
        doc = "Keep all drawing pages in step with the 3D model. Off stops pages\n"
              "updating unless page override is allowed. Read each time a page\n"
              "decides whether to update."),
    ParamBool('HandleFaces', True, subpath='General',
        title = "Handle Faces",
        doc = "Find the faces of each view, needed for hatching and face colours.\n"
              "Off is faster. Takes effect when a view is recomputed."),
    ParamBool('HidePageScrollBars', False, subpath='General',
        title = "Hide page view scroll bars",
        doc = "Hide the scroll bars of a page view. Off, the page shows thin bars\n"
              "laid over it, clear of the overlay panels, while it scrolls or the\n"
              "pointer is near them. The page still pans with the mouse, the wheel\n"
              "and the keys. Applies at once to open pages."),
    ParamInt('KbPan', 1, subpath='General',
        title = "Kb Pan",
        doc = "Direction of horizontal movement of a drawing page with the arrow\n"
              "keys: 1 normal, -1 reversed (used as a multiplier). Read when a\n"
              "page view is opened."),
    ParamInt('KbScroll', 1, subpath='General',
        title = "Kb Scroll",
        doc = "Direction of vertical movement of a drawing page with the arrow\n"
              "keys: 1 normal, -1 reversed. Read when a page view is opened."),
    ParamBool('KeepPagesUpToDate', True, subpath='General',
        title = "Keep Pages Up To Date",
        doc = "New pages keep themselves in step with the model. Applies to pages\n"
              "created afterwards; each page has its own Keep Updated property."),
    ParamFloat('MarkPickRadius', 5.0, subpath='General',
        title = "Center mark pick radius (px)",
        doc = "How far from a centre mark's cross, in screen pixels, the pointer "
              "still highlights and picks it. The same at any zoom. Larger makes "
              "marks easier to hit but may cover what lies next to them. Range 1 "
              "to 50. Applies to pages drawn afterwards. Replaces Mark Fuzz, which "
              "was a width on the paper: a stored Mark Fuzz is converted once."),
    ParamBool('PickByKind', True, subpath='General',
        title = "Pick By Kind",
        doc = "When several things lie under the pointer on a page, highlights and picks a "
              "point first (vertex, cosmetic vertex or centre mark), then an edge, then a "
              "leader line or arrow, then a label (dimension text, balloon or annotation), then "
              "a face; the nearest of one kind. A label over an edge is then grabbed beside the "
              "edge, not on it. Turn off to pick what is drawn on top. Applies at once."),
    ParamBool('NewFaceFinder', False, subpath='General',
        title = "New Face Finder",
        doc = "Use the newer algorithm to find the faces of a view. Takes effect\n"
              "when a view is recomputed."),
    ParamBool('PageRendererVg', False, subpath='General',
        title = "Draw Pages with the 3D Renderer",
        doc = "Draws drawing pages through the 3D view's renderer instead of "
              "Qt's scene items. A big page with many views moves and zooms faster "
              "with this on: on a page of 24 views a frame took about half the time "
              "with the whole page in view, and about two thirds of it zoomed in. "
              "Where the 3D view draws with Vulkan, Metal or Direct3D, each frame of "
              "the page is copied back from the graphics card, which costs a little "
              "more than the direct path OpenGL takes. Turn it off if a page looks "
              "different from the same page with it off. Applies at once to open pages."),
    ParamBool('PageRendererVgComposite', True, subpath='General',
        title = "Page Renderer Vg Composite",
        doc = "With the backend page renderer, show its picture of the page straight "
              "from the graphics card instead of copying it back to be shown like the "
              "rest of the window, which saves that copy at each redraw. This works "
              "only where the 3D view draws with OpenGL; with Vulkan, Metal or "
              "Direct3D the picture is always copied back. Turn it off if a page "
              "drawn this way looks different from the same page with the setting "
              "off. Applies at once."),
    ParamBool('PageRendererVgVerify', False, subpath='General',
        title = "Testing: page renderer drawn under the usual one",
        doc = "For testing the page renderer: also draws TechDraw pages the usual way, on top of "
              "it. Leave it off. On, while the 'Draw Pages with the 3D Renderer' setting is "
              "on, any difference between the two drawings shows on the page. Applies at once."),
    ParamBool('PageRendererVgRoundLineWidth', False, subpath='General',
        title = "Page Renderer Vg Round Line Width",
        doc = "With the backend page renderer, round a line's width down to a "
              "whole tenth of a millimetre (0.35 mm as 0.3), the way TechDraw's "
              "pages drew lines before exact widths. Turn it on only to match "
              "drawings made that way. Off, a line is as wide as it is asked to "
              "be. Its dashes are counted in the width it is drawn at. Applies "
              "at once to open pages."),
    ParamInt('ProjectionAngle', 0, subpath='General',
        title = "Projection Angle",
        doc = "Projection convention of new pages and projection groups: 0 first\n"
              "angle, 1 third angle, 2 Page: a new projection group follows its\n"
              "page, and a new page is first angle."),
    ParamBool('restoreCosmetic', True, subpath='General',
        title = "Restore Cosmetic",
        doc = "Read cosmetic vertices, edges and centre lines when a document is\n"
              "opened. Off skips them, to open a file whose cosmetic data is\n"
              "damaged."),
    ParamInt('ScrubCount', 0, subpath='General',
        title = "Scrub Count",
        doc = "Number of extra clean-up passes over the edges produced by hidden\n"
              "line removal in a new view. Applies to views created afterwards."),
    ParamBool('SectionFuseFirst', False, subpath='General',
        title = "Section Fuse First",
        doc = "New section views fuse the source shapes into one before cutting.\n"
              "Slower, but needed for some overlapping shapes. Applies to\n"
              "sections created afterwards."),
    ParamBool('SectionUsePreviousCut', False, subpath='General',
        title = "Section Use Previous Cut",
        doc = "A new section whose base view is itself a section cuts the already\n"
              "cut shape instead of the original. Applies to sections created\n"
              "afterwards."),
    ParamBool('ShadedUnderlayBackend', True, subpath='General',
        title = "Shaded Underlay Backend",
        doc = "Render the shaded picture under a view with the rendering backend;\n"
              "off falls back to capturing it from the 3D view."),
    ParamInt('ShadedUnderlayMaxFaces', 5000, subpath='General',
        title = "Shaded Underlay Max Faces",
        doc = "Largest number of faces of a shape for which the shaded underlay\n"
              "works out a colour per face; above it the shape gets one colour."),
    ParamBool('ShowDetailHighlight', True, subpath='General',
        title = "Show Detail Highlight",
        doc = "New detail views show the highlight outline in their source view.\n"
              "Applies to detail views created afterwards."),
    ParamBool('ShowDetailMatting', True, subpath='General',
        title = "Show Detail Matting",
        doc = "New detail views show the matting, the frame around the detail.\n"
              "Applies to detail views created afterwards."),
    ParamBool('ShowSectionEdges', True, subpath='General',
        title = "Show Section Edges",
        doc = "Draw the edges of the cut surface in section views. Takes effect\n"
              "when a section is redrawn."),
    ParamBool('StoreProjectedGeometry', True, subpath='General',
        title = "Store Projected Geometry",
        doc = "Keep each view's projected geometry in the document so that\n"
              "reopening it does not project again. Off makes pages rebuild when\n"
              "opened and keeps files smaller."),
    ParamFloat('SnapLimitFactor', 0.05, subpath='General',
        title = "View Snapping Factor",
        doc = "How close a dragged view must come to lining up with another view "
              "before it snaps into line, as a fraction of the other view's size "
              "(0.05: within 5 percent of its width or height). 0 to 1; raise it "
              "to snap from farther away. Read during each drag."),
    ParamBool('SnapViews', True, subpath='General',
        title = "Snap View Alignment",
        doc = "A view dragged on the page snaps into line with another view, "
              "level or above it, and a section view onto the line from its base "
              "view. Hold Alt while dragging to place it freely. Read during each "
              "drag."),
    ParamFloat('TemplateDotSize', 5.0, subpath='General',
        title = "Template Dot Size",
        doc = "Size in mm of the click boxes that mark the editable texts of a\n"
              "page template. Takes effect when a template is loaded again."),
    ParamFloat('VertexScale', 3.0, subpath='General',
        title = "Vertex Scale",
        doc = "Size of vertex dots as a multiple of the visible line width.\n"
              "Applies to views and cosmetic vertices created afterwards."),
    ParamFloat('gridSpacing', 10.0, subpath='General',
        title = "Grid Spacing",
        doc = "Spacing in mm of the grid on a new drawing page. Applies to pages\n"
              "created afterwards; each page has its own Grid Spacing property."),
    ParamBool('multiSelection', False, subpath='General',
        title = "Multi Selection",
        doc = "Clicking adds to the selection without holding Ctrl. Applies at\n"
              "once."),
    ParamBool('showGrid', False, subpath='General',
        title = "Show Grid",
        doc = "New drawing pages show a grid. Applies to pages created\n"
              "afterwards; each page has its own Show Grid property."),

    # ------------------------------------------------------------------
    # The other sub-groups, as far as their settings have a default that is
    # a plain value. Where a reader and its page disagreed the default is
    # the reader's: ShowCenterMarks (off; the page showed it on) and
    # TolSizeAdjust (0.5; the page showed 0.8).
    #
    # Not listed: HLR/HardViz, which the page stores and nothing reads.

    # --- Decorations
    ParamInt('BalloonArrow', 0, subpath='Decorations',
        title = "Balloon Arrow",
        doc = "Arrowhead at the end of a new balloon's leader line, as an index\n"
              "into the list of arrow styles. Applies to balloons created\n"
              "afterwards."),
    ParamInt('BalloonShape', 0, subpath='Decorations',
        title = "Balloon Shape",
        doc = "Shape of a new balloon: 0 circular, 1 none, 2 triangle, 3\n"
              "inspection, 4 hexagon, 5 square, 6 rectangle, 7 line. Applies to\n"
              "balloons created afterwards."),
    ParamFloat('CenterMarkScale', 0.5, subpath='Decorations',
        title = "Center Mark Scale",
        doc = "Size of the centre marks of arcs and circles in a new view, as a\n"
              "factor. Applies to views created afterwards."),
    ParamFloat('CosmoCLExtend', 3.0, subpath='Decorations',
        title = "Cosmo CLExtend",
        doc = "Distance in mm by which a new cosmetic centre line extends beyond\n"
              "the geometry it is drawn on."),
    ParamInt('CutSurfaceDisplay', 2, subpath='Decorations',
        title = "Cut Surface Display",
        doc = "How a new section shows its cut surface: 0 hidden, 1 solid colour,\n"
              "2 SVG hatch, 3 PAT hatch. Applies to sections created afterwards."),
    ParamInt('MattingStyle', 0, subpath='Decorations',
        title = "Matting Style",
        doc = "Outline of detail views and of their highlight in the source view:\n"
              "0 circle, 1 square. Takes effect when detail views are recomputed."),
    ParamInt('MaxSVGTile', 10000, subpath='Decorations',
        title = "Max SVGTile",
        doc = "Largest number of SVG tiles used to hatch one face. 1 to 1000000.\n"
              "A limit that keeps a very fine hatch from freezing the program."),
    ParamBool('PrintCenterMarks', False, subpath='Decorations',
        title = "Print Center Marks",
        doc = "Include centre marks when a page is printed or exported. Takes\n"
              "effect at the next print or redraw."),
    ParamBool('PyramidOrtho', True, subpath='Decorations',
        title = "Pyramid Ortho",
        doc = "Keep a filled-triangle balloon end symbol upright instead of\n"
              "turning it with the leader line. Takes effect when balloons are\n"
              "redrawn."),
    ParamBool('SectionLineMarks', True, subpath='Decorations',
        title = "Section Line Marks",
        doc = "New views show marks where the section line of a complex section\n"
              "changes direction. Applies to views created afterwards."),
    ParamBool('ShowCenterMarks', False, subpath='Decorations',
        title = "Show Center Marks",
        doc = "New views show centre marks on arcs and circles. Applies to views\n"
              "created afterwards."),
    ParamFloat('SvgOverlapFactor', 1.25, subpath='Decorations',
        title = "Svg Overlap Factor",
        doc = "How far the tiled SVG hatch reaches beyond the face it fills, as a\n"
              "factor of the face size. Raise it if a hatch leaves gaps at the\n"
              "edge of a face."),
    ParamFloat('SymbolFactor', 1.25, subpath='Decorations',
        title = "Symbol Factor",
        doc = "Size factor for welding symbols. Takes effect when welding symbols\n"
              "are redrawn."),

    # --- Dimensions
    ParamInt('AltDecimals', 2, subpath='Dimensions',
        title = "Alt Decimals",
        doc = "Number of decimals in dimension values when Use Global Decimals is\n"
              "off. Takes effect when dimensions are recomputed."),
    ParamInt('ArrowStyle', 0, subpath='Dimensions',
        title = "Arrow Style",
        doc = "Arrowhead style for dimensions, as an index into the list of arrow\n"
              "styles. Takes effect when dimensions are redrawn."),
    ParamBool('AutoCorrectRefs', True, subpath='Dimensions',
        title = "Auto Correct Refs",
        doc = "When the geometry a dimension refers to has changed, try to find\n"
              "the matching geometry again. Read each time a dimension is\n"
              "recomputed."),
    ParamFloat('BalloonKink', 5.0, subpath='Dimensions',
        title = "Balloon Kink",
        doc = "Length in mm of the short segment between a new balloon and the\n"
              "bend of its leader line. Applies to balloons created afterwards."),
    ParamFloat('GapASME', 0.0, subpath='Dimensions',
        title = "Gap ASME",
        doc = "Gap between the measured point and the start of the extension line\n"
              "for ASME dimensions, as a factor. Applies to dimensions created\n"
              "afterwards."),
    ParamFloat('GapISO', 0.0, subpath='Dimensions',
        title = "Gap ISO",
        doc = "Gap between the measured point and the start of the extension line\n"
              "for ISO dimensions, as a factor. Applies to dimensions created\n"
              "afterwards."),
    ParamBool('ShowUnits', False, subpath='Dimensions',
        title = "Show Units",
        doc = "Append the unit to dimension values. Takes effect when dimensions\n"
              "are recomputed."),
    ParamBool('SnapDimensions', True, subpath='Dimensions',
        title = "Snap Dimensions",
        doc = "The text of a new straight dimension snaps, while dragged, to the "
              "middle of its line and into line with parallel dimensions. Sets "
              "each new dimension's Allow Snap; hold Alt while dragging to place "
              "the text freely."),
    ParamFloat('SnapDimensionsChainFactor', 0.2, subpath='Dimensions',
        title = "Dimension Chain Snapping Factor",
        doc = "How close a dragged dimension text must come to lining up with a "
              "parallel dimension, or to one stacking distance from it, before it "
              "snaps there, as a fraction of the stacking distance. 0 to 1; read "
              "during each drag."),
    ParamFloat('SnapDimensionsTextFactor', 0.4, subpath='Dimensions',
        title = "Dimension Text Snapping Factor",
        doc = "How close a dragged dimension text must come to the middle of its "
              "line before it snaps there, as a fraction of the stacking distance. "
              "0 to 1; read during each drag."),
    ParamFloat('SymbolSize', 64.0, subpath='Dimensions',
        title = "Symbol Size",
        doc = "Nominal size of the welding symbol pictures; the supplied symbols\n"
              "are drawn at 64. Change only for a symbol set drawn at another\n"
              "size."),
    ParamFloat('TileTextAdjust', 0.75, subpath='Dimensions',
        title = "Tile Text Adjust",
        doc = "Text size of a new welding symbol relative to the dimension font\n"
              "size. Applies to welding symbols created afterwards."),
    ParamFloat('TolSizeAdjust', 0.5, subpath='Dimensions',
        title = "Tol Size Adjust",
        doc = "Size of tolerance text relative to the dimension text. Takes\n"
              "effect when dimensions are redrawn."),
    ParamBool('UseGlobalDecimals', True, subpath='Dimensions',
        title = "Use Global Decimals",
        doc = "Show dimension values with the number of decimals set for the\n"
              "whole program. Off uses the alternate decimals instead."),
    ParamString('formatSpec', '%.2w', subpath='Dimensions',
        title = "Format Spec",
        doc = "Format of dimension values when global decimals are not used, in\n"
              "printf style, for example %.2f; with w in place of f trailing\n"
              "zeros are dropped."),

    # --- the Dimension tool (upstream 26.3's names, register 541)
    ParamBool('SingleDimensioningTool', True, subpath='dimensioning',
        title = "Single Dimensioning Tool",
        doc = "Show the Dimension tool on the toolbar, which makes whichever "
              "dimension fits what you pick. Alone, it is one button that also "
              "holds every other dimension tool in its list, showing the last "
              "one used. With Separated Dimensioning Tools on too, it is a button "
              "of its own. Takes effect when the workbench is activated again."),
    ParamBool('SeparatedDimensioningTools', False, subpath='dimensioning',
        title = "Separated Dimensioning Tools",
        doc = "Show a button for each kind of dimension -- length, horizontal, "
              "radius and the others -- on the toolbar, rather than one button "
              "holding them all. Takes effect when the workbench is activated "
              "again."),
    ParamBool('DimensioningDiameter', True, subpath='dimensioning',
        title = "Dimensioning Diameter",
        doc = "The Dimension tool may give a circle or an arc a diameter. With "
              "Dimensioning Radius also on, a circle gets a diameter and an arc a "
              "radius first, and M changes it."),
    ParamBool('DimensioningRadius', True, subpath='dimensioning',
        title = "Dimensioning Radius",
        doc = "The Dimension tool may give a circle or an arc a radius. With "
              "Dimensioning Diameter also on, a circle gets a diameter and an arc "
              "a radius first, and M changes it."),
    ParamBool('ContinuousCreationMode', True,
        title = "Continuous Creation Mode",
        doc = "After the Dimension tool places a dimension it stays on for the "
              "next one, until Esc or the right button. Off, it ends after "
              "each."),

    # --- HLR
    ParamBool('HardHid', False, subpath='HLR',
        title = "Hard Hid",
        doc = "New views show hidden hard edges. Applies to views created\n"
              "afterwards; each view has its own property."),
    ParamBool('IsoHid', False, subpath='HLR',
        title = "Iso Hid",
        doc = "New views show hidden iso-parameter lines. Applies to views\n"
              "created afterwards."),
    ParamBool('IsoViz', False, subpath='HLR',
        title = "Iso Viz",
        doc = "New views show visible iso-parameter lines. Applies to views\n"
              "created afterwards."),
    ParamBool('SeamHid', False, subpath='HLR',
        title = "Seam Hid",
        doc = "New views show hidden seam lines. Applies to views created\n"
              "afterwards."),
    ParamBool('SeamViz', False, subpath='HLR',
        title = "Seam Viz",
        doc = "New views show visible seam lines. Applies to views created\n"
              "afterwards."),
    ParamBool('SmoothHid', False, subpath='HLR',
        title = "Smooth Hid",
        doc = "New views show hidden smooth edges, where faces meet tangentially.\n"
              "Applies to views created afterwards."),
    ParamBool('SmoothViz', True, subpath='HLR',
        title = "Smooth Viz",
        doc = "New views show visible smooth edges, where faces meet\n"
              "tangentially. Applies to views created afterwards."),

    # --- PAT
    ParamFloat('GeomWeight', 0.1, subpath='PAT',
        title = "Geom Weight",
        doc = "Line width of the PAT hatch on the cut surface of a new section.\n"
              "Applies to sections created afterwards."),
    ParamInt('MaxSeg', 10000, subpath='PAT',
        title = "Max Seg",
        doc = "Largest number of line segments used to draw the PAT hatch of one\n"
              "face. 1 to 1000000. A limit that keeps a very fine hatch from\n"
              "freezing the program."),
    ParamString('NamePattern', 'Diamond', subpath='PAT',
        title = "Name Pattern",
        doc = "Name of the pattern, within the PAT file, used for new geometric\n"
              "hatches. Applies to hatches created afterwards."),

    # --- Colors
    ParamBool('ClearFace', False, subpath='Colors',
        title = "Clear Face",
        doc = "Faces of new views are transparent instead of filled with the face\n"
              "colour. Applies to views created afterwards."),
    ParamBool('LightOnDark', False, subpath='Colors',
        title = "Light On Dark",
        doc = "Draw pages in light colours for a dark page background. Printing\n"
              "and export always use the normal colours. Takes effect when a page\n"
              "is redrawn."),
    ParamBool('Monochrome', False, subpath='Colors',
        title = "Monochrome",
        doc = "With Light on dark, draw everything in the single light text\n"
              "colour instead of lightened colours. Takes effect when a page is\n"
              "redrawn."),

    # --- Labels
    ParamString('LabelFont', 'osifont', subpath='Labels',
        title = "Label font",
        doc = "Font of view labels, and the font new dimensions, balloons and\n"
              "annotations start with."),
    ParamFloat('LabelSize', 2.5, subpath='Labels',
        title = "Label size",
        doc = "Text size of view labels in mm, and the size new annotations start\n"
              "with."),

    # --- LeaderLine
    ParamBool('AutoHorizontal', True, subpath='LeaderLine',
        title = "Leader line auto horizontal",
        doc = "New leader lines end in a horizontal segment."),

    # --- Rez
    ParamFloat('Resolution', 10.0, subpath='Rez',
        title = "Scene resolution",
        doc = "Scene units per millimetre of a drawing page. Read once when the\n"
              "TechDraw user interface is loaded."),

    # --- Tracker
    ParamFloat('TrackerWeight', 4.0, subpath='Tracker',
        title = "Tracker line width",
        doc = "Line width of the rubber band lines drawn while a tool tracks the\n"
              "mouse on a page."),

    # --- debug
    ParamBool('allowCrazyEdge', False, subpath='debug',
        title = "Diagnostic: keep implausible edges in views",
        doc = "For diagnosing TechDraw views: keeps projected edges that look broken, not "
              "dropping them. Leave it off. Dropped are edges shorter than 0.00001 mm or longer "
              "than 10 m on the page and very stretched curves; on, they are drawn, often as "
              "stray lines. Hatch lines too."),
    ParamBool('debugDetail', False, subpath='debug',
        title = "Diagnostic: write detail view shapes to files",
        doc = "For developers: writes a detail view's intermediate shapes to files as it "
              "recomputes. Leave it off. On, each recompute of a detail view writes BREP files "
              "whose names start with DVD into the current working folder, replacing the last "
              "ones."),
    ParamBool('debugSection', False, subpath='debug',
        title = "Diagnostic: write section view shapes to files",
        doc = "For developers: writes a section view's intermediate shapes to files as it "
              "recomputes. Leave it off. On, each recompute of a section view writes BREP files "
              "whose names start with DVS (DCS for a complex section) into the current working "
              "folder, replacing the last ones."),

    # --- Colours. PreSelectColor and SelectColor are 0 while they are not
    # set, and 0 follows the highlight and selection colours of the 3D view
    # (PreferencesGui, which is where the 3D view's are known). A colour that
    # is chosen is never 0: its last byte is 255. FaceColor was read with
    # 0xFFFFFF, which as a packed colour is 0x00FFFFFF, cyan: a new view on a
    # profile that never stored the key had cyan faces. White is what the
    # Colors page shows and what was meant. Background, Hatch and GeomHatch
    # are the readers' (grey 112; green), where the page showed 211 and black.
    ParamHex('PreSelectColor', 0, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Preselection colour",
        doc = "Colour of what the pointer is over in a page view. 0, the value\n"
              "while it is not set, follows the preselection colour of the 3D\n"
              "view. Read at each hover."),
    ParamHex('SelectColor', 0, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Selection colour",
        doc = "Colour of what is selected in a page view. 0, the value while it\n"
              "is not set, follows the selection colour of the 3D view. Read at\n"
              "each selection."),
    ParamHex('Background', 0x707070FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Page view background",
        doc = "Colour of the area around the sheet in a page view, where it does\n"
              "not follow the 3D view (BackgroundAs3DView). Applies at once."),
    ParamBool('BackgroundAs3DView', True, subpath='Colors',
        title = "Page view background as the 3D view's",
        doc = "Draw the area around the sheet in a page view as the background\n"
              "of the 3D view is drawn: its colour or its gradient, following the\n"
              "theme. Off, it has the page view's own background colour. Applies\n"
              "at once."),
    ParamHex('CutSurfaceColor', 0xD3D3D3FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Cut surface colour",
        doc = "Colour of the cut surface of new sections that show it as a solid\n"
              "colour. Applies to sections created afterwards."),
    ParamHex('FaceColor', 0xFFFFFFFF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Face colour",
        doc = "Fill colour of the faces of new views. Applies to views created\n"
              "afterwards; each view has its own Face Color property."),
    ParamHex('GeomHatch', 0x000000FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Geometric hatch colour",
        doc = "Line colour of new geometric (PAT) hatches; black unless you "
              "choose another. Applies to hatches created afterwards."),
    ParamHex('Hatch', 0x000000FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Hatch colour",
        doc = "Colour of new SVG hatches, and of the hatching of new sections; "
              "black unless you choose another. Applies to hatches created "
              "afterwards."),
    ParamHex('DimensionErrorColor', 0xE01B1BFF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Dimension error colour",
        doc = "Colour a dimension in error is drawn in: its last good drawing,\n"
              "kept on the page for the user to repair or delete. Lightened on a\n"
              "dark page like any colour, but never turned into the monochrome\n"
              "text colour. Takes effect when the dimension is redrawn."),
    ParamHex('HiddenColor', 0x000000FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Hidden line colour",
        doc = "Colour of hidden lines. Takes effect when a view is redrawn."),
    ParamHex('LightTextColor', 0xFFFFFFFF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Light text colour",
        doc = "The one colour everything is drawn in while Light on dark and\n"
              "Monochrome are both on."),
    ParamHex('NormalColor', 0x000000FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Normal colour",
        doc = "Colour of lines and text that are not selected, and the colour new\n"
              "cosmetic lines and annotations start with."),
    ParamHex('PageColor', 0xFFFFFFFF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Sheet colour",
        doc = "Colour of the sheet in a page view."),
    ParamHex('TemplateUnderlineColor', 0x0000FFFF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Template click box colour",
        doc = "Colour of the click boxes on the editable texts of a template.\n"
              "Read when a template is loaded."),
    ParamHex('gridColor', 0x000000FF, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Grid colour",
        doc = "Colour of the page grid."),
    ParamHex('BreaklineColor', 0x000000FF, subpath='Decorations', proxy=ParamColor(transparency=False),
        title = "Break line colour",
        doc = "Colour of the break lines of broken views."),
    ParamHex('CenterColor', 0x000000FF, subpath='Decorations', proxy=ParamColor(transparency=False),
        title = "Centre line colour",
        doc = "Colour of centre lines and centre marks."),
    ParamHex('HighlightColor', 0x000000FF, subpath='Decorations', proxy=ParamColor(transparency=False),
        title = "Detail highlight colour",
        doc = "Colour of the detail highlight in new views. Applies to views\n"
              "created afterwards."),
    ParamHex('SectionColor', 0x000000FF, subpath='Decorations', proxy=ParamColor(transparency=False),
        title = "Section line colour",
        doc = "Colour of section lines."),
    ParamHex('VertexColor', 0x000000FF, subpath='Decorations', proxy=ParamColor(transparency=False),
        title = "Vertex colour",
        doc = "Colour of vertex dots, and the colour new cosmetic vertices start\n"
              "with."),
    ParamHex('DimensionColor', 0x000000FF, subpath='Dimensions', param_name='Color', proxy=ParamColor(transparency=False),
        title = "Dimension colour",
        doc = "Colour of dimensions and balloons."),
    ParamHex('LeaderLineColor', 0x000000FF, subpath='LeaderLine', param_name='Color', proxy=ParamColor(transparency=False),
        title = "Leader line colour",
        doc = "Colour of leader lines; new leaders and rich annotations start\n"
              "with it."),
    ParamHex('TrackerColor', 0xFF0000FF, subpath='Tracker', proxy=ParamColor(transparency=False),
        title = "Tracker colour",
        doc = "Colour of the rubber band lines drawn while a tool tracks the\n"
              "mouse on a page."),

    # --- Line widths, styles and standards. Decorations/LineStyleHighlight
    # is retired: the Annotation page stored its detail highlight style there
    # and nothing that draws read it, so the choice never took. The page
    # stores HighlightStyle now, which is what draws; a LineStyleHighlight
    # left in a profile is not read. LineStyleSection is the default of a new view's section
    # line, as upstream; the key SectionLine, a pen style no page stored,
    # is gone. General/EdgeCapStyle was read with
    # 0x20, which is none of its three values and was taken as round, as 0 is.
    ParamInt('LineGroup', 2, subpath='Decorations',
        title = "Line group",
        doc = "The set of line widths new drawing objects start with, named by "
              "its thick line: FC 0.50mm (the default) draws visible edges 0.50, "
              "dimensions and hidden lines 0.25, text and symbols 0.35 mm. Pick a "
              "heavier group, FC 0.70mm, for A1 and A0 sheets. Drawings keep "
              "their widths."),
    ParamInt('LineStyleCenter', 4, subpath='Decorations',
        title = "Centre line style",
        doc = "Line style of centre lines, as an index into the lines of the\n"
              "active line standard, counted from 0. Takes effect when views are\n"
              "redrawn."),
    ParamInt('LineStyleHidden', 1, subpath='Decorations',
        title = "Hidden line style",
        doc = "Line style of hidden lines, as an index into the lines of the\n"
              "active line standard, counted from 0. Takes effect when views are\n"
              "redrawn."),
    ParamInt('LineStyleBreak', 0, subpath='Decorations',
        title = "Break line style",
        doc = "Line style of the break lines of new broken views, as an index\n"
              "into the lines of the active line standard, counted from 0.\n"
              "Applies to views created afterwards."),
    ParamInt('BreakType', 2, subpath='Decorations',
        title = "Break type",
        doc = "How breaks are drawn in new broken views: 0 not at all, 1 zig-zag,\n"
              "2 simple. Applies to views created afterwards."),
    ParamInt('LineStyleSection', 3, subpath='Decorations',
        title = "Section line style",
        doc = "Line style of the section line of new views, as an index into the\n"
              "lines of the active line standard, counted from 0. Applies to\n"
              "views created afterwards."),
    ParamInt('HighlightStyle', 2, subpath='Decorations',
        title = "Detail highlight style",
        doc = "Line style of the detail highlight in new views: the number of a line "
              "of the active line standard, counted from 1. Applies to views created "
              "afterwards."),
    ParamInt('CenterLine', 2, subpath='Decorations',
        title = "Centre line pen style",
        doc = "Pen style of centre line items: 1 solid, 2 dashed, 3 dotted, 4\n"
              "dash-dot, 5 dash-dot-dot. Read as each centre line item is made."),
    ParamInt('CenterLineStyle', 2, subpath='Decorations', hidden=True, session_only=True,
        doc = "Retired: nothing reads it. It was a pen style (2, dashed) every new\n"
              "cosmetic line started with, read as the line standard's dashed\n"
              "line -- Hidden -- and had no place in the preferences. A value an\n"
              "older version saved is dropped at start and never saved again.\n"
              "Centre lines take Centre line style (LineStyleCenter); new\n"
              "cosmetic lines start Continuous."),
    ParamInt('HiddenLine', 0, subpath='General',
        title = "Hidden edge pen style",
        doc = "Pen style of an edge marked hidden: 0 solid, 1 dashed, 2 dotted, 3\n"
              "dash-dot, 4 dash-dot-dot. Read when an edge is marked hidden."),
    ParamInt('EdgeCapStyle', 0, subpath='General',
        title = "Line end shape",
        doc = "Shape of line ends: 0 round, 1 square, 2 flat. Flat or square ends\n"
              "suit drawings printed 1:1 as cutting guides. Read as pens are\n"
              "made."),
    ParamInt('LineStandard', 1, subpath='Standards',
        title = "Line standard",
        doc = "Line standard in use, as an index into the standards found in the\n"
              "line definition folder. Read each time line definitions are\n"
              "loaded."),
    ParamInt('SectionLineStandard', 1, subpath='Standards',
        title = "Section line standard",
        doc = "Where the arrows and letters of a section line sit: 0 as ANSI and\n"
              "ASME have them, 1 as ISO has them. Read each time a section line\n"
              "is drawn."),

    # --- What was read as another type, or under another name, than its page
    # stored. IsoCount was read as a Bool and LineSpacingFactorISO as an Int;
    # their spin boxes store an Int and a Float. "Use Polygon Approximation" of
    # the HLR page stored HLR/UsePolygon while new views read
    # General/CoarseView; the page stores CoarseView now. SectionUpdateDelay was
    # read from a group of its own, through a path with two colons.
    ParamInt('IsoCount', 0, subpath='HLR',
        title = "Iso-parameter line count",
        doc = "Number of iso-parameter lines per face in new views. Applies to\n"
              "views created afterwards."),
    ParamBool('CoarseView', False, subpath='General',
        title = "Use polygon approximation",
        doc = "New views use the fast polygon approximation for hidden lines:\n"
              "quicker, but curves become short straight segments and faces are\n"
              "not found. Applies to views created afterwards; each view has its\n"
              "own Coarse View property."),
    ParamFloat('LineSpacingFactorISO', 2.0, subpath='Dimensions',
        title = "Line spacing, ISO",
        doc = "Space between the dimension line and the text of new ISO\n"
              "dimensions, as a multiple of the line width. Applies to dimensions\n"
              "created afterwards."),
    ParamInt('SectionUpdateDelay', 300, subpath='General',
        title = "Section update delay",
        doc = "Time in milliseconds between a change in the section view dialog\n"
              "and the update of the section while live update is on. At least\n"
              "100."),

    # --- The five of Dimensions whose default was a constant elsewhere, or a
    # character outside ASCII: it is written here by its number.
    ParamFloat('ArrowSize', 1.5, subpath='Dimensions',
        title = "Arrow size",
        doc = "Size in mm of dimension arrowheads. Applies to dimensions created\n"
              "afterwards; each dimension has its own Arrow Size property."),
    ParamFloat('FontSize', 2.5, subpath='Dimensions',
        title = "Dimension font size",
        doc = "Text size in mm of dimensions and of other annotation text that\n"
              "follows it. Applies to dimensions created afterwards."),
    ParamString('DiameterSymbol', '\u2300', subpath='Dimensions',
        title = "Diameter symbol",
        doc = "Character placed in front of the value of new diameter dimensions, by default the "
              "diameter sign. It is written into a dimension's Format Spec when the dimension is "
              "made or its Type changes, so existing dimensions keep theirs."),
    ParamInt('StandardAndStyle', 0, subpath='Dimensions',
        title = "Dimension standard and style",
        doc = "Standard and text placement of new dimensions: 0 ISO oriented, 1\n"
              "ISO referencing, 2 ASME inlined, 3 ASME referencing. Applies to\n"
              "dimensions created afterwards."),

    # --- File names. Each is empty until one is chosen, and empty means the file
    # or folder supplied with the program, wherever that is installed.
    ParamString('TemplateFile', '', subpath='Files',
        title = "Template file",
        doc = "Template of a new page. Empty uses A4_LandscapeTD.svg, supplied\n"
              "with the program."),
    ParamString('TemplateDir', '', subpath='Files',
        title = "Template folder",
        doc = "Folder the template chooser opens in. Empty uses the one supplied\n"
              "with the program."),
    ParamString('LineGroupFile', '', subpath='Files',
        title = "Line group file",
        doc = "File of line groups -- sets of line widths. Empty uses the one\n"
              "supplied with the program."),
    ParamString('FileHatch', '', subpath='Files',
        title = "Hatch file",
        doc = "SVG file new hatches take their pattern from. Empty uses\n"
              "simple.svg, supplied with the program."),
    ParamString('WeldingDir', '', subpath='Files',
        title = "Welding symbol folder",
        doc = "Folder of welding symbols. Empty uses the AWS symbols supplied\n"
              "with the program."),
    ParamString('LineDefLocation', '', subpath='Files',
        title = "Line definition folder",
        doc = "Folder of the line standard definitions. Empty uses the one\n"
              "supplied with the program."),
    ParamString('LineElementLocation', '', subpath='Files',
        title = "Line element folder",
        doc = "Folder of the line element definitions of the line standards.\n"
              "Empty uses the one supplied with the program."),
    ParamString('FilePattern', '', subpath='PAT',
        title = "PAT file",
        doc = "PAT file new geometric hatches take their pattern from. Empty uses\n"
              "FCPAT.pat, supplied with the program."),
    ParamHex('TileColor', 0x000000ff, subpath='Colors', proxy=ParamColor(transparency=False),
        title = "Welding symbol tile colour",
        doc = "Colour the tiles of a welding symbol are drawn in. On no page.\n"
              "Takes effect when a tile is next drawn."),
    # what the program keeps for itself; the section task reads the group
    ParamBool('SectionLiveUpdate', True, subpath='General',
        title = "Section task: live update",
        doc = "'Live update' of the section view task was last checked: the\n"
              "section follows each change in the task at once. Stored when the\n"
              "box is clicked."),
]

def declare():
    params_utils.declare_begin(sys.modules[__name__])
    params_utils.declare_end(sys.modules[__name__])

def define():
    params_utils.define(sys.modules[__name__])
