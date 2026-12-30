// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_EDITLINE_H
#define TECHDRAWGUI_EDITLINE_H

#include <string>
#include <vector>

namespace TechDrawGui
{

/** Changes the line \a tag names in \a lines, a view's CosmeticEdges or CenterLines, by
 * \a edit(line). Nothing if it is not there.
 *
 * A line changed where it stands is a change the open transaction never sees, so Undo
 * cannot take it back: change a clone, set the list with it, and delete the old line
 * after -- the transaction copies the list as it is set (register 431).
 */
template<typename Line, typename ListProperty, typename Edit>
void editLine(ListProperty& lines, const std::string& tag, Edit edit)
{
    std::vector<Line*> values = lines.getValues();
    for (auto& value : values) {
        if (value->getTagAsString() == tag) {
            Line* old = value;
            value = old->clone();
            edit(value);
            lines.setValues(values);
            delete old;
            return;
        }
    }
}

}  // namespace TechDrawGui

#endif
