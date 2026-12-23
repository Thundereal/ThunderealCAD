/***************************************************************************
 *   Copyright (c) 2023 WandererFan <wandererfan@gmail.com>                *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

//! a class for handling standard ISO128 and ANSI Y14.2 line types and their dash
//! patterns
//! ISO standard lines are defined by a sequence of graphical elements as in
//! the dotted line (line type 7): DOT, GAP
//! each graphical element (DOT, GAP, DASH, etc) has a standard length in units
//! of the line's width.
//! the graphical elements and line definitions are stored in csv files.
//! ANSI lines standards are not numbered, but we assign a number as a convenient
//! reference.
//! ANSI standard lines are defined similarly to ISO, but the element lengths
//! are defined in mm, and do not vary with pen width.
//! ASME standard lines do not specify the element lengths at all, so we have
//! chosen values generally equal to those for ISO128


#ifndef DASHEDLINEGENERATOR_H
#define DASHEDLINEGENERATOR_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <string>
#include <vector>

#include <memory>
#include <vector>

#include <QPen>

namespace TechDraw {

class BaseGeom;
using BaseGeomPtr = std::shared_ptr<BaseGeom>;

class TechDrawExport LineGenerator {
public:
    LineGenerator();
    ~LineGenerator() = default;

    enum LINESTANDARD
    {
        ANSI,
        ISO,
        ASME
    };

    QPen getBestPen(size_t lineNumber, Qt::PenStyle qtStyle, double width);
    QPen getLinePen(size_t lineNumber, double nominalLineWidth);
    //! Whether a line of the standard is drawn at all: one whose pattern is
    //! "noline" is not (ASME's 11, "Other plane"). A list of styles leaves it
    //! out, as a line given it could not be seen, nor picked again
    bool isDrawn(size_t lineNumber);

    /** Whether a pen draws a centre line's pattern: a long mark, a gap, a shorter
     * mark -- a dash or a dot -- and a gap. A dashed or a dotted line is none.
     */
    static bool isCentrePattern(const QPen& pen);
    /** The pattern of a centre line laid out from its middle (register 946).
     *
     * A pen's pattern begins at the line's end and stops where the line does: on a
     * small hole the long dash left the circle uncrossed on one side. Here an open
     * line of \a length (mm) begins and ends with the long mark and has one in its
     * middle, the pattern stretched or squeezed to come out even; one so short that
     * the long mark would be under 3 mm is drawn plain, as ISO 128 has it for small
     * circles.
     *
     * \a marks: on a closed line, the places along it, in mm from where it starts,
     * that are to have a long mark -- the holes of a bolt circle; the pattern is
     * fitted between each two. None: one at its start.
     *
     * A pen with another pattern is left as it is.
     */
    static void layCentreLine(QPen& pen, double length, bool closed = false,
                              std::vector<double> marks = {});
    /** layCentreLine() for a view's line \a geom, a straight line, an arc or a circle.
     *
     * \a edges: the view's lines; a circle with its centre on \a geom gets a long
     * mark there. \a start and \a increasing: the angle at which the path of a
     * circle starts, and whether the angle grows along it (radians, in the view's
     * coordinates, y down). The two ways a page is drawn both ask here.
     */
    static void layCentreLine(QPen& pen, const BaseGeomPtr& geom,
                              const std::vector<BaseGeomPtr>& edges, double start,
                              bool increasing);

    static int fromQtStyle(Qt::PenStyle style);
    static std::vector<std::string> getAvailableLineStandards();
    static std::string getLineStandardsBody();

    //! if the line standard changes during a lineGenerator's life time
    //! then the elements and line descriptions need to be reloaded using the
    //! new standard.
    void reloadDescriptions();
    //! get line descriptions from memory
    std::vector<std::string> getLoadedDescriptions();
    //! get line descriptions from file
    static std::vector<std::string> getLineDescriptions();

    static bool isProportional(size_t standardIndex);
    bool isCurrentProportional();
    static std::string getBodyFromString(std::string inString);

private:
    static std::map<std::string, double> loadElements();
    static std::vector< std::vector<std::string> > getLineDefinitions();

    std::map<std::string, double> m_elementDefs;
    std::vector< std::vector<std::string> > m_lineDefs;
    std::vector< std::string > m_lineDescs;
};

}

#endif
