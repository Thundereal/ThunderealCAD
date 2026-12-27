// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_RENAMEDCOMMANDS_H
#define GUI_RENAMEDCOMMANDS_H

#include <string>
#include <vector>

#include <FCGlobal.h>

namespace Gui
{

/** The names commands and workbenches had in older versions (register 1227)
 *
 * A user has them in toolbars and shortcuts of their own, in macros and in the
 * settings. They are asked for only where a name finds nothing: a command that is
 * there by an old name, an add-on's, is the one that name means. Names only: that
 * a command of today's name is there is for the caller to see.
 */
namespace RenamedCommands
{

/// Today's name of the command, empty if there is none
GuiExport std::string today(const std::string& old);

/// The workbench that brings the command of the old name today, empty if unknown
GuiExport std::string broughtBy(const std::string& old);

/// What comes nearest today to a command that is gone, to be told; else empty
GuiExport std::string nearest(const std::string& old);

/// The names today's command had
GuiExport std::vector<std::string> before(const std::string& name);

/// Today's name of the workbench, empty if there is none
GuiExport std::string workbenchToday(const std::string& old);

/// The names today's workbench had
GuiExport std::vector<std::string> workbenchBefore(const std::string& name);

}  // namespace RenamedCommands
}  // namespace Gui

#endif  // GUI_RENAMEDCOMMANDS_H
