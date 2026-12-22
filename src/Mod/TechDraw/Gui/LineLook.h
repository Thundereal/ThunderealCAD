// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_LINELOOK_H
#define TECHDRAWGUI_LINELOOK_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <map>
#include <string>
#include <vector>

#include <QColor>
#include <QRect>

#include <Mod/TechDraw/App/Cosmetic.h>

class QPainter;

namespace TechDraw
{
class DrawViewPart;
class LineGenerator;
}

namespace TechDrawGui
{

/// How a line of a view looks -- an edge of the part, a cosmetic line, a centre
/// line -- read, and written into the open transaction. One place for the line
/// list of Change Appearance of Lines and the page's item menu (register 375).
/// A line is named by its edge number in the view.
namespace LineLook
{

/// The look a line has: its own format's, or for an edge of the part with
/// none, the view's
TechDraw::LineFormat of(TechDraw::DrawViewPart* view, int index);

/// The line number the page draws it in: a hidden edge has the hidden line
/// style whatever its format says
int drawnStyle(TechDraw::DrawViewPart* view, int index);

/// whether it is an edge of the part behind it, drawn in the hidden line style
bool isHiddenEdge(TechDraw::DrawViewPart* view, int index);

/// The tag of a cosmetic or a centre line, empty for an edge of the part
std::string cosmeticTag(TechDraw::DrawViewPart* view, int index);

/// The lines switched off one by one, which the page does not draw
std::vector<int> switchedOff(TechDraw::DrawViewPart* view);

/// Looks for the lines of one view, by what each kind is known by
struct Looks
{
    std::map<int, TechDraw::LineFormat> edges;              ///< by edge number
    std::map<std::string, TechDraw::LineFormat> cosmetics;  ///< by tag
    std::map<std::string, TechDraw::LineFormat> centres;    ///< by tag
    bool empty() const
    {
        return edges.empty() && cosmetics.empty() && centres.empty();
    }
    /// \a look for the line \a index of \a view, put with its kind
    void set(TechDraw::DrawViewPart* view, int index, const TechDraw::LineFormat& look);
};

/// Writes \a looks to \a view and draws it. The step is the caller's to open
/// and commit.
void write(TechDraw::DrawViewPart* view, const Looks& looks);

/// A sample of a line, over \a rect, in \a ink
void drawSample(QPainter* painter, const QRect& rect, TechDraw::LineGenerator* generator,
                int lineNumber, const QColor& ink);

/// Which of two colours reads better on \a ground: \a first where it stands
/// out 3 to 1 or more (WCAG's contrast)
QColor readable(const QColor& first, const QColor& second, const QColor& ground);

}  // namespace LineLook
}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_LINELOOK_H
