// SPDX-License-Identifier: LGPL-2.1-or-later

/** The Qt platform of every test setup_qt_test() builds (tests/CMakeLists.txt).
 *
 * QTEST_MAIN makes its QApplication on whatever platform the shell has:
 * on Linux the X or Wayland session DISPLAY/WAYLAND_DISPLAY name, and with
 * none, an abort at start ("qt.qpa.xcb: could not connect to display" --
 * QuantitySpinBox, OmniSearch and OmniControl on dell after its desktop
 * session ended, 2026-11-30); with a session whose monitor is asleep, paints
 * that never come (FormWidgets, 2ac013823b). None of these tests needs a
 * real window or GL: all five pass on the offscreen platform on Windows,
 * where it has no GL (InventorBuilder is QTEST_GUILESS_MAIN and has no
 * platform at all). So the platform is chosen here, in the binary, before
 * main() makes the application -- not in an environment someone has to
 * remember.
 *
 * FC_QT_TEST_PLATFORM=<platform> runs one on another platform (windows,
 * xcb, cocoa, ...), to watch it. A Qt test that needs a real window or GL
 * must not be built with setup_qt_test(); the GUI tests (tests/gui) are
 * where those live.
 */

#include <QByteArray>
#include <QtGlobal>

namespace
{
const bool platformChosen = [] {
    QByteArray platform = qgetenv("FC_QT_TEST_PLATFORM");
    if (platform.isEmpty()) {
        platform = "offscreen";
    }
    qputenv("QT_QPA_PLATFORM", platform);
    return true;
}();
}  // namespace
