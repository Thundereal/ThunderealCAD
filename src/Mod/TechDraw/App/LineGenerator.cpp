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

//! a class for handling standard ISO128, ANSI Y14.2 line types and their dash
//! patterns.  Additional standards can be added.
//! ISO standard lines are defined by a sequence of graphical elements as in
//! the dotted line (line type 7): DOT, GAP
//! each graphical element (DOT, GAP, DASH, etc) has a standard length in units
//! of the line's width.
//! the graphical elements and line definitions are stored in csv files.
//! ANSI lines standards are not numbered, but we assign a number as a convenient
//! reference.
//! ANSI standard lines are defined similarly to ISO, but the element lengths
//! are defined in mm, and do not vary with pen width.

//! the graphical elements and line definitions are stored in csv files.
//! these values only change if ISO128.20 or ANSI Y14.2 change

#include "PreCompiled.h"
#ifndef _PreComp_
#endif

#include <algorithm>
#include <chrono>
#include <cmath>
#include <locale>
#include <mutex>
#include <sstream>

#include <BRepAdaptor_Curve.hxx>
#include <GCPnts_AbscissaPoint.hxx>
#include <Standard_Failure.hxx>

#include <QVector>

#include <Base/Console.h>
#include <Base/Stream.h>

#include <Mod/TechDraw/App/Preferences.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/Geometry.h>
#include <Mod/TechDraw/App/LineNameEnum.h>

#include "Preferences.h"
#include "LineGenerator.h"

using namespace TechDraw;
using DU = DrawUtil;

LineGenerator::LineGenerator()
{
    reloadDescriptions();
//    m_elementDefs = loadElements();
//    m_lineDefs = getLineDefinitions();
//    m_lineDescs = getLineDescriptions();
}

void LineGenerator::reloadDescriptions()
{
    m_elementDefs = loadElements();
    m_lineDefs = getLineDefinitions();
    m_lineDescs = getLineDescriptions();
}

//! figure out an appropriate QPen from an iso line number and a Qt PenStyle
//! we prefer to use the ISO Line Number if available.
QPen LineGenerator::getBestPen(size_t isoNumber, Qt::PenStyle qtStyle, double width)
{
//    Base::Console().Message("DLG::getBestPen((%d, %d, %.3f)\n",
//                            isoNumber, qtStyle, width);
    // TODO: use TechDraw::LineFormat::InvalidLine here
    // Line numbers run from 1 to the number of definitions, the last one
    // included (getLinePen): with "<" the last line of every standard --
    // ASME's 17 "Chain", ISO's 15 -- fell through to the Qt style below and
    // came out continuous.
    if (isoNumber > 0 &&
        isoNumber <= m_lineDefs.size()) {
        // we have a valid line number, so use it
        return getLinePen(isoNumber, width);
    }
    int qtline = fromQtStyle(qtStyle);
    if (qtline > 0) {
        // we have a reasonable approximation of a Qt Style
        return getLinePen(qtline, width);
    }
    // no valid line and the qtStyle doesn't convert to a line numb45r
    // so we'll just make it continuous.
    return getLinePen(1, width);
}

//! create a QPen for a given line number and line width.  ISO lines are numbered
//! 1-15 and ANSI lines are 1-4(?)  The line width is the nominal width in mm.
bool LineGenerator::isDrawn(size_t lineNumber)
{
    return getLinePen(lineNumber, 1.0).style() != Qt::NoPen;
}

QPen LineGenerator::getLinePen(size_t lineNumber, double nominalLineWidth)
{
//    Base::Console().Message("LG::getLinePen(%d, %.3f)\n",
//                             lineNumber, nominalLineWidth);
    QPen linePen;
    linePen.setWidthF(nominalLineWidth);

    // Note: if the cap style is Round or Square, the lengths of the lines, or
    // dots/dashes within the line, will be wrong by 1 pen width.  To get the
    // exact line lengths or dash pattern, you must use Flat caps.  Flat caps
    // look terrible at the corners.
    linePen.setCapStyle((Qt::PenCapStyle)Preferences::LineCapStyle());

    double proportionalAdjust{1.0};
    if (!isCurrentProportional()) {
        // ANSI.Y14.2M.1992 lines are specified in actual element lengths, but Qt will draw
        // them as proportional to the line width.
        proportionalAdjust = nominalLineWidth;
    }

    // valid line numbers are [1, number of line definitions]
    // line 1 is always (?) continuous
    // 0 substitutes for LineFormat::InvalidLine here
    if (lineNumber < 2 ||
        lineNumber > m_lineDefs.size()) {
        // plain boring solid line (or possibly an invalid line number)
        linePen.setStyle(Qt::SolidLine);
        return linePen;
    }

    int lineIndex = lineNumber - 1;
    std::vector<std::string> elements = m_lineDefs.at(lineIndex);

    // there are some lines with numbers >1 that are also continuous, and
    // a dash pattern is not applicable.
    std::string naToken{"n/a"};
    if (elements.empty() || elements.front() == naToken) {
        // plain boring solid line (or possibly an invalid line number)
        linePen.setStyle(Qt::SolidLine);
        return linePen;
    }

    // there is at least one line style (ASME #11 Other) that is "invisible"
    std::string noLineToken{"noline"};
    if (elements.front() == noLineToken) {
        linePen.setStyle(Qt::NoPen);
        return linePen;
    }

    // interesting line styles
    linePen.setStyle(Qt::CustomDashLine);
    std::vector<double> dashPattern;
    bool firstElement(true);
    for (auto& entry : elements) {
        if (firstElement &&
            (entry == "Gap" || entry == "Space") ) {
            // some dash patterns MAY begin with a gap/space, but Qt dash patterns are always
            // "mark, space, mark, space", so we handle this by offsetting the pattern
            // and skipping the first element.
            linePen.setDashOffset(static_cast< double >(m_elementDefs[entry]) / proportionalAdjust);
            firstElement = false;
            continue;
        }
        firstElement = false;
        dashPattern.push_back(static_cast< double >(m_elementDefs[entry]) / proportionalAdjust);
    }

#if QT_VERSION < QT_VERSION_CHECK(5, 14, 0)
    QVector<double> qDashPattern = QVector<double>::fromStdVector(dashPattern);
#else
    QVector<double> qDashPattern(dashPattern.begin(), dashPattern.end());
#endif

    linePen.setDashPattern(qDashPattern);
    linePen.setWidthF(nominalLineWidth);
    return linePen;
}


bool LineGenerator::isCentrePattern(const QPen& pen)
{
    if (pen.style() != Qt::CustomDashLine) {
        return false;
    }
    const QVector<qreal> p = pen.dashPattern();
    return p.size() == 4 && p[0] > p[2];
}

void LineGenerator::layCentreLine(QPen& pen, double length, bool closed,
                                  std::vector<double> marks)
{
    if (!isCentrePattern(pen) || pen.widthF() <= 0.0 || length <= 0.0) {
        return;
    }
    const QVector<qreal> plain = pen.dashPattern();
    const double period = plain[0] + plain[1] + plain[2] + plain[3];
    // a pattern is counted in the pen's width
    const double whole = length / pen.widthF();
    // Squeezed further than this it is no pattern any more: a long mark under 3 mm,
    // whatever the line's width, or a gap that the marks' round ends close
    constexpr double LongMark = 3.0;
    constexpr double Gap = 1.5;
    const double least =
        std::max(LongMark / (plain[0] * pen.widthF()), Gap / std::min(plain[1], plain[3]));

    if (!closed) {
        // a long mark, then an even number of periods, each ending in one
        double half = std::max(1.0, std::round((whole - plain[0]) / (2.0 * period)));
        auto fitOf = [&]() { return whole / (plain[0] + 2.0 * half * period); };
        // rather fewer and longer marks than too short ones
        while (half > 1.0 && fitOf() < least) {
            half -= 1.0;
        }
        const double fit = fitOf();
        if (fit < least) {
            pen.setStyle(Qt::SolidLine);
            return;
        }
        QVector<qreal> fitted;
        for (const qreal part : plain) {
            fitted.push_back(part * fit);
        }
        pen.setDashPattern(fitted);
        pen.setDashOffset(0.0);
        return;
    }

    for (double& mark : marks) {
        mark = std::fmod(std::fmod(mark, length) + length, length) / pen.widthF();
    }
    std::sort(marks.begin(), marks.end());
    // two circles about one point are one place
    const double same = 0.5 * plain[0];
    marks.erase(std::unique(marks.begin(), marks.end(),
                            [same](double a, double b) { return b - a < same; }),
                marks.end());
    if (marks.size() > 1 && marks.front() + whole - marks.back() < same) {
        marks.pop_back();
    }
    if (marks.empty()) {
        marks.push_back(0.0);
    }

    // on, off, on, off: from the middle of the first place's long mark all round to
    // it again. A mark that goes on from the one before is one with it.
    QVector<qreal> laid;
    auto on = [&laid](double part) {
        if (laid.size() % 2 == 1) {
            laid.back() += part;
        }
        else {
            laid.push_back(part);
        }
    };
    // the renderer counts a pattern's parts in a byte
    constexpr int Most = 250;
    for (size_t i = 0; i < marks.size(); ++i) {
        const double next = i + 1 < marks.size() ? marks[i + 1] : marks.front() + whole;
        const double way = next - marks[i];
        double count = std::max(1.0, std::round(way / period));
        while (count > 1.0 && way / (count * period) < least) {
            count -= 1.0;
        }
        const double fit = way / (count * period);
        if (fit < least) {
            on(way);
            continue;
        }
        if (laid.size() + 4.0 * count > Most) {
            laid.clear();
            break;
        }
        on(0.5 * plain[0] * fit);
        for (int n = 0; n < static_cast<int>(count); ++n) {
            laid.push_back(plain[1] * fit);
            laid.push_back(plain[2] * fit);
            laid.push_back(plain[3] * fit);
            on((n + 1 < count ? 1.0 : 0.5) * plain[0] * fit);
        }
    }
    double first = marks.front();
    if (laid.isEmpty()) {
        // too long to be written out: the plain pattern, even all round
        const double fit = whole / (std::max(1.0, std::round(whole / period)) * period);
        for (const qreal part : plain) {
            laid.push_back(part * fit);
        }
        first -= 0.5 * laid[0];
    }
    else if (laid.size() == 1) {
        pen.setStyle(Qt::SolidLine);
        return;
    }
    else {
        // the last part is on, as the first is: one mark, at the pattern's start
        const double last = laid.back();
        laid.pop_back();
        laid[0] += last;
        first -= last;
    }
    pen.setDashPattern(laid);
    // the pattern starts at `first`; the line starts before it
    pen.setDashOffset(std::fmod(whole - std::fmod(first + whole, whole), whole));
}

void LineGenerator::layCentreLine(QPen& pen, const BaseGeomPtr& geom,
                                  const std::vector<BaseGeomPtr>& edges, double start,
                                  bool increasing)
{
    if (!geom || !isCentrePattern(pen)) {
        return;
    }
    if (geom->getGeomType() == CIRCLE) {
        const auto circle = std::static_pointer_cast<Circle>(geom);
        const double radius = circle->radius;
        // a hole on the bolt circle: its centre as near to it as a thin line is wide
        constexpr double OnLine = 0.1;
        std::vector<double> marks;
        for (const BaseGeomPtr& edge : edges) {
            if (!edge || edge == geom || edge->getCosmetic()
                || (edge->getGeomType() != CIRCLE && edge->getGeomType() != ARCOFCIRCLE)) {
                continue;
            }
            const Base::Vector3d out =
                std::static_pointer_cast<Circle>(edge)->center - circle->center;
            if (std::fabs(std::hypot(out.x, out.y) - radius) > OnLine) {
                continue;
            }
            const double angle = std::atan2(out.y, out.x) - start;
            marks.push_back((increasing ? angle : -angle) * radius);
        }
        layCentreLine(pen, 2.0 * M_PI * radius, true, marks);
        return;
    }
    double length = 0.0;
    if (geom->getGeomType() == GENERIC) {
        const auto& points = std::static_pointer_cast<Generic>(geom)->points;
        for (size_t i = 1; i < points.size(); ++i) {
            length += (points[i] - points[i - 1]).Length();
        }
    }
    else if (geom->getGeomType() == ARCOFCIRCLE && !geom->getOCCEdge().IsNull()) {
        try {
            BRepAdaptor_Curve curve(geom->getOCCEdge());
            length = GCPnts_AbscissaPoint::Length(curve);
        }
        catch (const Standard_Failure&) {
            return;
        }
    }
    layCentreLine(pen, length);
}

//! convert Qt line style to closest ISO line number
int LineGenerator::fromQtStyle(Qt::PenStyle style)
{
//    Base::Console().Message("DLG::fromQtStyle(%d)\n", style);

    int result { 0 };
    // the 4 standard Qt::PenStyles and ISO128 equivalents
    int dashed = 2;
    int dotted = 7;
    int dashDot = 10;
    int dashDotDot = 12;
    // By the body's name. The preference is a place in the sorted list of
    // the files found -- ANSI, ASME, ISO with the ones shipped -- and was
    // compared with the enum's ANSI, ISO, ASME: ASME was taken for ISO and
    // ISO for ASME.
    const std::string body = getLineStandardsBody();
    if (body == "ANSI") {
        dashed = 2;
        dotted = 2;  // no dotted line in Ansi Y14.2?
        dashDot = 2;
        dashDotDot = 2;
    }
    if (body == "ASME") {
        dashed = 2;
        dotted = 16;
        dashDot = 17;
        dashDotDot = 14;
    }

    switch (style) {
        case Qt::NoPen:
        case Qt::SolidLine:
            result = 1;
            break;
        case Qt::DashLine:
            result = dashed;
            break;
        case Qt::DotLine:
            result = dotted;
            break;
        case Qt::DashDotLine:
            result = dashDot;
            break;
        case Qt::DashDotDotLine:
            result = dashDotDot;
            break;
        case Qt::CustomDashLine:
            // not sure what to do here.  we would have to match the custom pattern
            // to the patterns of the ISO lines and set the dash pattern accordingly.
            result = 2;
            break;
        default:
            result = 0;
    }
    return result;
}


//! return the standard lengths for the various graphical elements described in ISO128,
//! ANSI Y14.2 standards file
std::map<std::string, double> LineGenerator::loadElements()
{
//    Base::Console().Message("DLG::loadElements()\n");
    std::map<std::string, double> result;
    // open file, for each record, parse element name and length, then insert into
    // the output map.

    std::string parmFile = Preferences::currentElementDefFile();
    std::string record;
    Base::FileInfo fi(parmFile);
    Base::ifstream inFile(fi, std::ifstream::in);
    if(!inFile.is_open()) {
        Base::Console().Message( "Cannot open line element def file: %s\n", parmFile.c_str());
        return result;
    }
    std::string line;
    while ( std::getline(inFile, line) ){
        if ( line.empty() || line.at(0) == '#' ) {
            // this is a comment or a blank line, ignore it
            continue;
        }
        std::vector<std::string> tokens = DU::tokenize(line, ",");
        // should be 2 tokens: elementName, elementLength
        if (tokens.size() < 2) {
            continue;
        }
        // A length may have a fraction -- ANSI's Gap is 1.5 mm -- and is
        // read the same in any locale; one that is not a number leaves the
        // element undefined (register 368: read as a whole number, the
        // 1.5 was 1)
        std::istringstream in(tokens.back());
        in.imbue(std::locale::classic());
        double length = 0.0;
        if (in >> length) {
            result[tokens.front()] = length;
        }
    }
    inFile.close();
    return result;
}


//! load the line definition file into memory
std::vector< std::vector<std::string> > LineGenerator::getLineDefinitions()
{
//    Base::Console().Message("DLG::loadLineDefinitions()\n");
    std::vector< std::vector<std::string> > lineDefs;
    std::string record;
    Base::FileInfo fi(Preferences::currentLineDefFile());
    Base::ifstream inFile(fi, std::ifstream::in);
    if(!inFile.is_open()) {
        Base::Console().Message( "Cannot open line def file: %s\n", fi.filePath().c_str());
        return lineDefs;
    }

    std::string line;
    while ( std::getline(inFile, line) ) {
        if (line.empty() ||
            line.at(0) == '#') {
            // this is a comment or a blank line, ignore it
            continue;
        }
        // strip out any null tokens that may be caused by trailing ',' in the input
        std::vector<std::string> validTokens;
        for (auto& token : DU::tokenize(line, ",")) {
            if (!token.empty()) {
                validTokens.emplace_back(token);
            }
        }
        // a row too short to hold a pattern still counts: the rows are
        // looked up by their place
        std::vector<std::string> lineDefRow;
        if (validTokens.size() > 2) {
            lineDefRow.insert(lineDefRow.end(), validTokens.begin()+2, validTokens.end());
        }
        lineDefs.push_back(lineDefRow);
    }

    inFile.close();
    return lineDefs;
}

//! retrieve a sorted list of available line definition files.
//!
//! The folder is read once for the place the preference names, and again
//! no sooner than two seconds after. This is asked for EVERY EDGE that is
//! drawn -- getLinePen() asks isCurrentProportional(), which asks for the
//! list -- and each asking listed the folder and asked the file system
//! about every entry in it. On one load of a document with ten pages that
//! was 14.5 s of the GUI thread's 44, where the file system is watched and
//! a question to it is dear (docs/HandsOnLog.md, entry 47); it is thousands
//! of folder listings anywhere. A standard added to the folder is found
//! within the two seconds.
std::vector<std::string> LineGenerator::getAvailableLineStandards()
{
    static std::mutex guard;
    static std::string scannedLocation;
    static std::vector<std::string> scanned;
    static std::chrono::steady_clock::time_point scannedAt;
    static bool haveScanned = false;

    const std::string location = Preferences::lineDefinitionLocation();
    const auto now = std::chrono::steady_clock::now();
    std::lock_guard<std::mutex> lock(guard);
    if (haveScanned && location == scannedLocation
        && now - scannedAt < std::chrono::seconds(2)) {
        return scanned;
    }

    std::vector<std::string> result;
    std::string lineDefToken{"LineDef"};
    Base::FileInfo fi(location);
    auto fiAll = fi.getDirectoryContent();
    for (auto& entry : fiAll) {
        if (!entry.isFile()) {
            continue;
        }
        auto fileName = entry.fileNamePure();
        size_t position = fileName.find(lineDefToken);
        if (position != std::string::npos) {
            result.emplace_back(fileName.substr(0, position - 1));
        }
    }
    std::sort(result.begin(),result.end());
    scanned = result;
    scannedLocation = location;
    scannedAt = now;
    haveScanned = true;
    return result;
}


//! get the descriptions of the lines already loaded into this LineGenerator object
std::vector<std::string> LineGenerator::getLoadedDescriptions()
{
    return m_lineDescs;
}


//! extract the line description fields from the current definition file
std::vector<std::string> LineGenerator::getLineDescriptions()
{
    std::vector<std::string> lineDescs;
    std::string record;
    Base::FileInfo fi(Preferences::currentLineDefFile());
    Base::ifstream inFile(fi, std::ifstream::in);
    if(!inFile.is_open()) {
        Base::Console().Message( "Cannot open line def file: %s\n", fi.filePath().c_str());
        return lineDescs;
    }

    std::string line;
    while ( std::getline(inFile, line) ) {
        if (line.empty() ||
            line.at(0) == '#') {
            // this is a comment or a blank line, ignore it
            continue;
        }
        // strip out any null tokens that may be caused by trailing ',' in the input
        std::vector<std::string> validTokens;
        for (auto& token : DU::tokenize(line, ",")) {
            if (!token.empty()) {
                validTokens.emplace_back(token);
            }
        }
        lineDescs.push_back(validTokens.size() > 1 ? validTokens[1] : std::string());
    }

    inFile.close();
    return lineDescs;
}


//! returns a string identifying the standards body which issued the active line
//! standard
std::string  LineGenerator::getLineStandardsBody()
{
    // The preference may name a standard that is not there: fewer files
    // than when it was stored, or none found at all. This is read by a view
    // provider as it is made, where throwing loses the object its view.
    size_t activeStandard = static_cast<size_t>(Preferences::lineStandard());
    std::vector<std::string> choices = getAvailableLineStandards();
    if (choices.empty()) {
        return {};
    }
    return getBodyFromString(choices[activeStandard < choices.size() ? activeStandard : 0]);
}


//! returns true if line elements of the current standard are proportional
//! to line width (as in ISO), or false if the elements have a constant length
//! (as in ANSI)
bool LineGenerator::isCurrentProportional()
{
    return isProportional(Preferences::lineStandard());
}


//! returns true if line elements of the specified standard are proportional
//! to line width (as in ISO), or false if the elements have a constant length
//! (as in ANSI)
bool LineGenerator::isProportional(size_t standardIndex)
{
    std::vector<std::string> choices = getAvailableLineStandards();
    if (standardIndex >= choices.size()) {
        // we don't have a standard for the specified index.
        return true;
    }
    std::string bodyName = getBodyFromString(choices.at(standardIndex));
    if (bodyName == "ANSI") {
        return false;
    }
    return true;
}


//! returns the standards body name from a standard name in the form
//! body.standard.section.revision
std::string LineGenerator::getBodyFromString(std::string inString)
{
    size_t firstDot = inString.find(".");
    if (firstDot == std::string::npos) {
        // An entry without a dot: any file with "LineDef" in its name is
        // listed, so a stray one in the definitions folder gets here. No
        // body, rather than an exception out of whoever asked -- a view
        // provider being made, for one.
        return {};
    }
    return inString.substr(0, firstDot);
}
