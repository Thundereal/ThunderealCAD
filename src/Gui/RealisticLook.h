/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#ifndef GUI_REALISTIC_LOOK_H
#define GUI_REALISTIC_LOOK_H

#include <string>
#include <vector>

#include <FCGlobal.h>

namespace App {
class Property;
class PropertyContainer;
}

namespace Gui {

/** The standard look a view takes when its shading becomes realistic.
 *
 * The values are the `realistic=` ones of RenderParams.py and ViewParams.py.
 * They go into the view's own Render_* and RenderShadow_* properties, so the
 * panel, the property editor and the renderer all see what is drawn.
 *
 * A value the user has set is never touched. Which ones those are is kept by
 * name in the hidden property Render_SetByUser. It is made at the first change
 * by hand or the first switch to the look, and starts with every setting that
 * is not at the program's default then: a file, or a preference, that says
 * something else says it for the user. A view that has seen neither has no
 * such property and writes nothing.
 *
 * A preference that is not at the program's default goes before the look too,
 * unless useStandard() was asked for. So does one that the user has set in the
 * shading panel of a realistic view, whatever its value: notePreference()
 * keeps those by name in the hidden preference RealisticSetByUser.
 *
 * Some of the values go with the room the view stands in: how bright it is, its
 * lamp and the shadow of that. Choosing another room of a realistic view
 * brings them, but for those the user has set.
 *
 * The container is a 3D view or what stands in for one (a served page).
 */
namespace RealisticLook {

/// Give the settings that are not the user's the values of the look, or with
/// \a on false the ordinary ones
GuiExport void apply(App::PropertyContainer *view, bool on);

/// The user has changed the preference behind this setting from a realistic
/// view: it is the user's from now on, at the program's default too
GuiExport void notePreference(const char *name);

/// Forget what the user has set, here and by notePreference(), and give the
/// view the whole look
GuiExport void useStandard(App::PropertyContainer *view);

/// The rooms to offer for Render_PBREnvPreset, by their numbers and in this
/// order. An earlier one only where it is the \a current one.
GuiExport std::vector<long> offeredRooms(long current);

/// The names of all rooms by their numbers, with a null at the end
GuiExport const char *const *roomNames();

/// The name of the property that keeps the names
GuiExport const char *userListName();

/// The names of the settings that are the user's in this view, or in a saved
/// view made before those were noted
GuiExport std::vector<std::string> userValues(const App::PropertyContainer *view);

/// After a saved view wrote the settings it carries into the view: of those,
/// \a users are the user's now, the others are the view's own matter again.
/// One made in the realistic shading keeps its room.
GuiExport void afterSavedView(App::PropertyContainer *view,
                              const std::vector<std::string> &carried,
                              const std::vector<std::string> &users, bool on);

/// Whether any setting of the look is the user's own in this view
GuiExport bool hasUserValues(const App::PropertyContainer *view);

/// A property of the view changed: note the name if the user did it. \a on
/// says that the view is realistic: another room brings its lamp then.
GuiExport void onChanged(App::PropertyContainer *view, const App::Property *prop, bool on);

/// Before a view reads its settings from a file: as if it never had the look
GuiExport void beforeRestore(App::PropertyContainer *view);

/// After that. A file from before the look keeps the picture it was saved with.
GuiExport void afterRestore(App::PropertyContainer *view, bool on);

/// While one lives, changes are the program's and not the user's
class GuiExport ProgramChange
{
public:
    ProgramChange();
    ~ProgramChange();
    ProgramChange(const ProgramChange &) = delete;
    ProgramChange &operator=(const ProgramChange &) = delete;
};

}  // namespace RealisticLook
}  // namespace Gui

#endif  // GUI_REALISTIC_LOOK_H
