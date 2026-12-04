// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_QTSETTINGSIMPORT_H
#define GUI_QTSETTINGSIMPORT_H

#include <FCGlobal.h>

class QSettings;

namespace Gui
{

/** The one-time take-over of what the program used to keep in QSettings.
 *
 * What the program kept in Qt's native settings -- the registry, a plist
 * under ~/Library/Preferences, ~/.config/<vendor>/<name>.conf -- is in the
 * parameters (user.cfg): no made user home moved the native store, so runs
 * on one wrote the account's own. What an account still has there is taken
 * over once: the date of the last cache check, a main window layout from
 * before the parameters held it (group "Qt<major>.<minor>" of the running
 * Qt), and the download manager's policy, size and list.
 *
 * Read only: neither function writes, clears or removes a QSettings, and
 * nothing else in the program does. Once: the marker
 * General/QtSettingsImported. Never on a made profile.
 */
//@{
/// Whether the take-over is still to be made: not on a made profile
/// (FREECAD_USER_HOME, FREECAD_USER_DATA, -u; Config "UserHomeMade"), and
/// not once the marker is set. The caller asks this BEFORE it makes the
/// native stores, so that a made profile does not even open them.
GuiExport bool qtSettingsImportDue(bool madeProfile);

/// Take over from \a own (the program's store: vendor and name) and \a
/// nameless (a QSettings() without an organization, the download
/// manager's). Sets the marker whatever it finds; a parameter already
/// there wins over the old value; a value that does not decode is left
/// out. Returns false, having done nothing, where the take-over is not due.
GuiExport bool importQtSettings(const QSettings& own, const QSettings& nameless, bool madeProfile);
//@}

}  // namespace Gui

#endif  // GUI_QTSETTINGSIMPORT_H
