# ***************************************************************************
# *   Copyright (c) 2023 edi <edi271@a1.net>               *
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
"""
Provides the TechDraw AxoLengthDimension GuiCommand.
00.01 2023/02/01 Basic version
00.02 2023/12/07 Calculate real 3D values if parallel to coordinate axis
"""

__title__ = "TechDrawTools.CommandAxoLengthDimension"
__author__ = "edi"
__url__ = "https://www.freecad.org"
__version__ = "00.02"
__date__ = "2023/12/07"

from PySide.QtCore import QT_TRANSLATE_NOOP

import FreeCAD as App
import FreeCADGui as Gui

import TechDrawTools.TDToolsUtil as Utils

import TechDraw
from math import degrees

class CommandAxoLengthDimension:
    """Creates a 3D length dimension."""

    def __init__(self):
        """Initialize variables for the command that must exist at all times."""
        pass

    def GetResources(self):
        """Return a dictionary with data that will be used by the button or menu item."""
        return {'Pixmap': 'actions/TechDraw_AxoLengthDimension.svg',
                'Accel': "",
                'MenuText': QT_TRANSLATE_NOOP("TechDraw_AxoLengthDimension", "Axonometric length dimension"),
                'ToolTip': QT_TRANSLATE_NOOP("TechDraw_AxoLengthDimension", "Create an axonometric length dimension<br>\
                - select first edge to define direction and length of the dimension line<br>\
                - select second edge to define the direction of the extension lines<br>\
                - optional: select two more vertexes which define the measurement instead of the length<br>\
                  of the first selected edge")}

    def Activated(self):
        """Run the following code when the command is activated (button press)."""
        vertexes = []
        edges = []
        if not Utils.getSelEdges(2):
            return
        edges = Utils.getSelEdges(2)
        vertexes = Utils.getSelVertexes(0)
        # the first edge measured along itself, unless two vertexes say otherwise
        byEdge = len(vertexes) < 2
        if byEdge:
            vertexes.append(edges[0].Vertexes[0])
            vertexes.append(edges[0].Vertexes[1])

        view = Utils.getSelView()
        # the selected geometry is at 1:1, the dimension's points and text are on the
        # page, at the view's scale (upstream 28ff03a081, 23297f5045)
        scale = view.getScale()

        StartPt, EndPt = edges[1].Vertexes[0].Point, edges[1].Vertexes[1].Point
        extLineVec = EndPt.sub(StartPt)
        StartPt, EndPt = edges[0].Vertexes[0].Point, edges[0].Vertexes[1].Point
        dimLineVec = EndPt.sub(StartPt)
        xAxis = App.Vector(1,0,0)
        extAngle = degrees(extLineVec.getAngle(xAxis))
        lineAngle = degrees(dimLineVec.getAngle(xAxis))

        if extLineVec.y < 0.0:
            extAngle = 180-extAngle
        if dimLineVec.y < 0.0:
            lineAngle = 180-lineAngle
        if abs(extAngle-lineAngle) <= 0.1:
            # 505: said, not silently nothing
            Utils.displayMessage(
                QT_TRANSLATE_NOOP("TechDraw_AxoLengthDimension", "Incorrect Selection"),
                QT_TRANSLATE_NOOP("TechDraw_AxoLengthDimension",
                                  "Select two edges that are not parallel: the first gives "
                                  "the dimension's direction and length, the second the "
                                  "direction of its extension lines."))
            return
        distanceDim=TechDraw.makeDistanceDim(view,'Distance',vertexes[0].Point*scale,vertexes[1].Point*scale)
        distanceDim.AngleOverride = True
        distanceDim.LineAngle = lineAngle
        distanceDim.ExtensionAngle = extAngle
        distanceDim.X = scale*(vertexes[0].Point.x+vertexes[1].Point.x)/2
        distanceDim.Y = scale*(vertexes[0].Point.y+vertexes[1].Point.y)/2
        distanceDim.recompute()

        # 504: the edge's true length in the model, measured at each
        # recompute and formatted as every dimension is
        source = self._source3d(view, self._firstEdgeName()) if byEdge else None
        if source:
            distanceDim.MeasureType = "True"
            distanceDim.References3D = [source]
            distanceDim.Label = distanceDim.Label.replace('Dimension','Dimension3D')
        else:
            # nothing in the model to measure (two vertexes picked, or an edge
            # with no source): the length worked out from the view, as before
            (px,py,pz) = Utils.getCoordinateVectors(view)
            arrowTips = distanceDim.getArrowPositions()
            value2D = (arrowTips[1].sub(arrowTips[0])).Length
            value3D = 1.0
            if self._checkParallel(px,dimLineVec):
                value3D = value2D/px.Length
            elif self._checkParallel(py,dimLineVec):
                value3D = value2D/py.Length
            elif self._checkParallel(pz,dimLineVec):
                value3D = value2D/pz.Length
            if value3D != 1.0:
                fomatted3DValue = self._formatValueToSpec(value3D,distanceDim.FormatSpec)
                distanceDim.Arbitrary = True
                distanceDim.Label = distanceDim.Label.replace('Dimension','Dimension3D')
                distanceDim.FormatSpec = fomatted3DValue

        distanceDim.recompute()
        view.requestPaint()
        Gui.Selection.clearSelection()

    def _firstEdgeName(self):
        """the first edge picked, by its name on the view"""
        for sel in Gui.Selection.getSelectionEx():
            for name in sel.SubElementNames:
                if name.startswith("Edge"):
                    return name
        return ""

    def _source3d(self, view, edgeName):
        """(source object, its edge name) that a projected edge comes from"""
        if not edgeName.startswith("Edge"):
            return None
        try:
            index = int(edgeName[4:])
            names = view.getEdgeNames()
        except Exception:
            return None
        if index >= len(names) or not names[index][1]:
            return None
        # the source element's mapped name, the projection's own tag
        # (";:H<hex>,E") after it
        mapped = names[index][1]
        tag = mapped.rfind(";:H")
        if tag >= 0:
            mapped = mapped[:tag]
        for src in list(view.Source) + list(getattr(view, "XSource", [])):
            try:
                count = len(src.Shape.Edges)
            except Exception:
                continue
            for i in range(1, count + 1):
                try:
                    if src.Shape.getElementMappedName("Edge%d" % i) == mapped:
                        return (src, "Edge%d" % i)
                except Exception:
                    break
        return None

    def IsActive(self):
        """Return True when the command should be active or False when it should be disabled (greyed)."""
        if App.ActiveDocument:
            return Utils.havePage() and Utils.haveView()
        else:
            return False

    def _checkParallel(self,v1,v2):
        '''Check if two vectors are parallel'''
        dot = abs(v1.dot(v2))
        mag = v1.Length*v2.Length
        return (abs(dot-mag)<0.1)

    def _formatValueToSpec(self, value, formatSpec):
        '''Calculate value using "%.nf" or "%.nw" formatSpec'''
        formatSpec = '{'+formatSpec+'}'
        formatSpec = formatSpec.replace('%',':')
        if formatSpec.find('w') > 0:
            formatSpec = formatSpec.replace('w','f')
            numDig = formatSpec.find(":.")
            if numDig != -1:
                numDig = numDig+2
                charList = list(formatSpec)
                digits = int(charList[numDig])
                value = round(value,digits)
                strValue = formatSpec.format(value)
                strValueList = list(strValue)
                while strValueList[-1] == '0':
                    strValueList.pop()
                if strValueList[-1] == '.':
                    strValueList.pop()
                return ''.join(strValueList)
        else:
            return formatSpec.format(value)

#
# The command must be "registered" with a unique name by calling its class.
Gui.addCommand('TechDraw_AxoLengthDimension', CommandAxoLengthDimension())
