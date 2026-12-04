// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <string>

#include <QByteArray>
#include <QDate>
#include <QPoint>
#include <QSettings>
#include <QSize>
#include <QString>
#include <QUrl>

#include <App/Application.h>
#include <Base/Parameter.h>

#include "QtSettingsImport.h"

namespace
{

ParameterGrp::handle prefs(const char* group)
{
    return App::GetApplication().GetParameterGroupByPath(
        (std::string("User parameter:BaseApp/Preferences/") + group).c_str());
}

bool hasText(const ParameterGrp::handle& grp, const char* name)
{
    for (const auto& v : grp->GetASCIIMap(name)) {
        if (v.first == name) {
            return true;
        }
    }
    return false;
}

bool hasBool(const ParameterGrp::handle& grp, const char* name)
{
    for (const auto& v : grp->GetBoolMap(name)) {
        if (v.first == name) {
            return true;
        }
    }
    return false;
}

}  // namespace

bool Gui::qtSettingsImportDue(bool madeProfile)
{
    if (madeProfile) {
        return false;
    }
    return !prefs("General")->GetBool("QtSettingsImported", false);
}

bool Gui::importQtSettings(const QSettings& own, const QSettings& nameless, bool madeProfile)
{
    if (!qtSettingsImportDue(madeProfile)) {
        return false;
    }
    prefs("General")->SetBool("QtSettingsImported", true);

    try {
        ParameterGrp::handle hCache = prefs("CacheDirectory");
        const QDate checked = own.value(QStringLiteral("LastCacheCheck")).toDate();
        if (checked.isValid() && !hasText(hCache, "LastCacheCheck")) {
            hCache->SetASCII("LastCacheCheck", checked.toString(Qt::ISODate).toUtf8().constData());
        }

        const int major = (QT_VERSION >> 0x10) & 0xff;
        const int minor = (QT_VERSION >> 0x08) & 0xff;
        const QString qtver = QStringLiteral("Qt%1.%2/").arg(major).arg(minor);
        ParameterGrp::handle hWindow = prefs("MainWindow");
        if (own.contains(qtver + QStringLiteral("Position"))
            && own.contains(qtver + QStringLiteral("Size")) && !hasText(hWindow, "Geometry")) {
            const QPoint pos = own.value(qtver + QStringLiteral("Position")).toPoint();
            const QSize size = own.value(qtver + QStringLiteral("Size")).toSize();
            if (size.isValid()) {
                hWindow->SetASCII("Geometry",
                                  QStringLiteral("%1 %2 %3 %4")
                                      .arg(pos.x())
                                      .arg(pos.y())
                                      .arg(size.width())
                                      .arg(size.height())
                                      .toUtf8()
                                      .constData());
            }
        }
        if (own.contains(qtver + QStringLiteral("Maximized")) && !hasBool(hWindow, "Maximized")) {
            hWindow->SetBool("Maximized", own.value(qtver + QStringLiteral("Maximized")).toBool());
        }
        if (own.contains(qtver + QStringLiteral("StatusBar")) && !hasBool(hWindow, "StatusBar")) {
            hWindow->SetBool("StatusBar", own.value(qtver + QStringLiteral("StatusBar")).toBool());
        }
        const QByteArray state = own.value(qtver + QStringLiteral("MainWindowState")).toByteArray();
        if (!state.isEmpty() && !hasText(hWindow, "MainWindowState")) {
            hWindow->SetASCII("MainWindowState", state.toBase64().constData());
        }

        // the download manager's: a nameless QSettings(), which is another
        // store than the program's own (no organization name is set)
        const QString dm = QStringLiteral("downloadmanager/");
        ParameterGrp::handle hDownload = prefs("DownloadManager");
        if (hDownload->IsEmpty()) {
            const QString policy =
                nameless.value(dm + QStringLiteral("removeDownloadsPolicy")).toString();
            if (!policy.isEmpty()) {
                hDownload->SetASCII("RemoveDownloadsPolicy", policy.toUtf8().constData());
            }
            const QSize size = nameless.value(dm + QStringLiteral("size")).toSize();
            if (size.isValid()) {
                hDownload->SetASCII("Size",
                                    QStringLiteral("%1 %2")
                                        .arg(size.width())
                                        .arg(size.height())
                                        .toUtf8()
                                        .constData());
            }
            for (int i = 0;; ++i) {
                const QString key = dm + QStringLiteral("download_%1_").arg(i);
                if (!nameless.contains(key + QStringLiteral("url"))) {
                    break;
                }
                ParameterGrp::handle hItem =
                    hDownload->GetGroup(("Download" + std::to_string(i)).c_str());
                hItem->SetASCII("Url",
                                nameless.value(key + QStringLiteral("url"))
                                    .toUrl()
                                    .toString()
                                    .toUtf8()
                                    .constData());
                hItem->SetASCII("Location",
                                nameless.value(key + QStringLiteral("location"))
                                    .toString()
                                    .toUtf8()
                                    .constData());
                hItem->SetBool("Done",
                               nameless.value(key + QStringLiteral("done"), true).toBool());
            }
        }
    }
    catch (...) {
        // an old value not taken over is no reason to stop the start
    }
    return true;
}
