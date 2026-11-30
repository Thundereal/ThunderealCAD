// SPDX-FileCopyrightText: 2026 Benjamin Nauck
// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PlatformTitleBarBackend.h"
#include "generic/GenericTitleBarBackend.h"
#include "customtitlebarkit/MenuIntegration.h"

#ifdef Q_OS_MACOS
#include "mac/MacGenericBackend.h"
#include <QGuiApplication>
#endif

#ifdef Q_OS_LINUX
#include "linux/LinuxTitleBarBackend.h"
#endif

bool PlatformTitleBarBackend::handleNativeEvent(const QByteArray &, void *, qintptr *)
{
    return false;
}

QWidget *PlatformTitleBarBackend::createNativeControlsWidget(QWidget *)
{
    return nullptr;
}

MenuIntegration *PlatformTitleBarBackend::createDefaultMenuIntegration(QObject *parent)
{
    return new DefaultMenuIntegration(parent);
}

std::unique_ptr<PlatformTitleBarBackend> PlatformTitleBarBackend::create()
{
    QByteArray mode = qgetenv("CUSTOMTITLEBARKIT_MODE");
    if (mode.toLower() == "generic")
        return std::make_unique<GenericTitleBarBackend>();
#ifdef Q_OS_MACOS
    // Both macOS backends take the window's winId() for an NSView. Only the
    // cocoa platform gives one: on another (offscreen, minimal) it is not, and
    // attach() crashed on it (MacTitleBarBackend::attach, under
    // QT_QPA_PLATFORM=offscreen). No native window, no native backend.
    if (QGuiApplication::platformName() != QLatin1String("cocoa"))
        return std::make_unique<GenericTitleBarBackend>();
    if (mode.toLower() == "mac-generic")
        return std::make_unique<MacGenericBackend>();
#endif
#ifdef Q_OS_LINUX
    if (mode.toLower() == "linux")
        return std::make_unique<LinuxTitleBarBackend>();
#endif
    return createPlatform();
}
