// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_HOVERHOLDER_H
#define TECHDRAWGUI_HOVERHOLDER_H

#include <Mod/TechDraw/TechDrawGlobal.h>

namespace TechDrawGui
{

/** An item of the page that keeps a look of its own while the pointer is over
 * it -- the preselect colour -- and puts it out at the hover's leave.
 *
 * It answers whether it holds that hover now, however it came to: so that one
 * Qt stopped hovering without a leave is told the pointer left. The page's
 * pick order (PagePick::Steer) switches hover off on the items above the one
 * it picks, and Qt drops such an item from its hover without telling it; an
 * item Qt hovered by replaying the last mouse event after the scene changed
 * (a redraw, a scroll) is one the page's own record of its hover never saw
 * (QGVPage::steeredMove). The reporter on stage 12f: "with no preselection,
 * there are a few items shown with preselection highlight".
 */
class TechDrawGuiExport HoverHolder
{
public:
    virtual ~HoverHolder() = default;
    /// whether the item is lit as hovered now
    virtual bool holdsHover() const = 0;
};

}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_HOVERHOLDER_H
