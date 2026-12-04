// SPDX-License-Identifier: LGPL-2.1-or-later

#include <QByteArray>
#include <QDate>
#include <QFile>
#include <QPoint>
#include <QSettings>
#include <QSize>
#include <QTemporaryDir>
#include <QTest>
#include <QUrl>

#include <App/Application.h>
#include <Base/Parameter.h>

#include "Gui/QtSettingsImport.h"
#include <src/App/InitApplication.h>

// The one-time take-over of the old Qt settings (Gui/QtSettingsImport.h),
// fed QSettings on ini files of the test's own. It runs on every platform
// and covers all of the take-over but the two constructions of the native
// stores in Gui/Application.cpp -- the registry on Windows, a plist on
// macOS -- which no test may open: they are the account's own.
//
// The parameters written are those of the test's own made home
// (tests::initApplication).
class testQtSettingsImport: public QObject
{
    Q_OBJECT

public:
    testQtSettingsImport()
    {
        tests::initApplication();
    }

private:
    static ParameterGrp::handle prefs(const char* group)
    {
        return App::GetApplication().GetParameterGroupByPath(
            (std::string("User parameter:BaseApp/Preferences/") + group).c_str());
    }

    static QString qtGroup()
    {
        return QStringLiteral("Qt%1.%2")
            .arg((QT_VERSION >> 0x10) & 0xff)
            .arg((QT_VERSION >> 0x08) & 0xff);
    }

    static QByteArray bytes(const QString& path)
    {
        QFile file(path);
        return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray("(unreadable)");
    }

    static void text(const QString& path, const QByteArray& content)
    {
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly | QIODevice::Truncate));
        file.write(content);
    }

    // Both stores written by Qt itself from typed values: what the old
    // program wrote, in the string forms an ini file holds them in.
    void seed(int tag)
    {
        {
            QSettings own(ownPath, QSettings::IniFormat);
            own.clear();
            own.setValue(QStringLiteral("LastCacheCheck"), QDate(2021, 3, 4 + tag));
            own.setValue(qtGroup() + QStringLiteral("/Position"), QPoint(31 + tag, 47));
            own.setValue(qtGroup() + QStringLiteral("/Size"), QSize(801, 603));
            own.setValue(qtGroup() + QStringLiteral("/Maximized"), true);
            own.setValue(qtGroup() + QStringLiteral("/StatusBar"), false);
            own.setValue(qtGroup() + QStringLiteral("/MainWindowState"),
                         QByteArray("\x00\x01state\xff", 8));
        }
        {
            QSettings nameless(namelessPath, QSettings::IniFormat);
            nameless.clear();
            nameless.setValue(QStringLiteral("downloadmanager/removeDownloadsPolicy"),
                              tag ? QStringLiteral("Exit") : QStringLiteral("SuccessFullDownload"));
            nameless.setValue(QStringLiteral("downloadmanager/size"), QSize(411 + tag, 307));
            for (int i = 0; i < 2; ++i) {
                const QString key = QStringLiteral("downloadmanager/download_%1_").arg(i);
                nameless.setValue(key + QStringLiteral("url"),
                                  QUrl(QStringLiteral("https://example.invalid/a%1-%2.zip")
                                           .arg(tag)
                                           .arg(i)));
                nameless.setValue(key + QStringLiteral("location"),
                                  QStringLiteral("/nowhere/a%1.zip").arg(i));
                nameless.setValue(key + QStringLiteral("done"), i == 0);
            }
        }
    }

    bool import(bool madeProfile = false)
    {
        const QSettings own(ownPath, QSettings::IniFormat);
        const QSettings nameless(namelessPath, QSettings::IniFormat);
        return Gui::importQtSettings(own, nameless, madeProfile);
    }

    static bool marker()
    {
        return prefs("General")->GetBool("QtSettingsImported", false);
    }

private Q_SLOTS:

    void initTestCase()
    {
        QVERIFY(dir.isValid());
        ownPath = dir.filePath(QStringLiteral("own.ini"));
        namelessPath = dir.filePath(QStringLiteral("nameless.ini"));
    }

    // every case starts from a profile that has had no take-over
    void init()
    {
        prefs("General")->RemoveBool("QtSettingsImported");
        prefs("CacheDirectory")->RemoveASCII("LastCacheCheck");
        prefs("MainWindow")->Clear();
        prefs("DownloadManager")->Clear();
        QFile::remove(ownPath);
        QFile::remove(namelessPath);
    }

    void allValuesAreTakenOverAndTheStoresLeftAlone()
    {
        seed(0);
        // the ini holds them in Qt's string forms, which is what is decoded
        const QByteArray ini = bytes(ownPath);
        QVERIFY2(ini.contains("LastCacheCheck=@Variant("), ini.constData());
        QVERIFY2(ini.contains("Position=@Point(31 47)"), ini.constData());
        QVERIFY2(ini.contains("Size=@Size(801 603)"), ini.constData());
        QVERIFY2(ini.contains("Maximized=true"), ini.constData());
        QVERIFY2(ini.contains("MainWindowState=@ByteArray("), ini.constData());
        const QByteArray other = bytes(namelessPath);

        QVERIFY(Gui::qtSettingsImportDue(false));
        QVERIFY(import());

        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string("2021-03-04"));
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string("31 47 801 603"));
        QCOMPARE(prefs("MainWindow")->GetBool("Maximized", false), true);
        QCOMPARE(prefs("MainWindow")->GetBool("StatusBar", true), false);
        QCOMPARE(QByteArray::fromBase64(prefs("MainWindow")->GetASCII("MainWindowState").c_str()),
                 QByteArray("\x00\x01state\xff", 8));
        auto dm = prefs("DownloadManager");
        QCOMPARE(dm->GetASCII("RemoveDownloadsPolicy"), std::string("SuccessFullDownload"));
        QCOMPARE(dm->GetASCII("Size"), std::string("411 307"));
        QVERIFY(dm->HasGroup("Download0"));
        QVERIFY(dm->HasGroup("Download1"));
        QVERIFY(!dm->HasGroup("Download2"));
        QCOMPARE(dm->GetGroup("Download0")->GetASCII("Url"),
                 std::string("https://example.invalid/a0-0.zip"));
        QCOMPARE(dm->GetGroup("Download1")->GetASCII("Location"), std::string("/nowhere/a1.zip"));
        QCOMPARE(dm->GetGroup("Download0")->GetBool("Done", false), true);
        QCOMPARE(dm->GetGroup("Download1")->GetBool("Done", true), false);
        QVERIFY(marker());
        // read only
        QCOMPARE(bytes(ownPath), ini);
        QCOMPARE(bytes(namelessPath), other);
    }

    void handWrittenStringFormsDecodeTheSame()
    {
        // As a store may hold them where it keeps strings: a plain ISO date,
        // the @-forms, "true"/"false" and "1"/"0".
        text(ownPath,
             QByteArray("[General]\nLastCacheCheck=2019-07-08\n\n[") + qtGroup().toLatin1()
                 + "]\nPosition=@Point(5 6)\nSize=@Size(700 500)\nMaximized=1\nStatusBar=false\n"
                   "MainWindowState=@ByteArray(abc)\n");
        text(namelessPath,
             "[downloadmanager]\nremoveDownloadsPolicy=Never\nsize=@Size(300 200)\n"
             "download_0_url=https://example.invalid/b.zip\ndownload_0_location=/nowhere/b.zip\n"
             "download_0_done=false\n");
        QVERIFY(import());
        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string("2019-07-08"));
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string("5 6 700 500"));
        QCOMPARE(prefs("MainWindow")->GetBool("Maximized", false), true);
        QCOMPARE(prefs("MainWindow")->GetBool("StatusBar", true), false);
        QCOMPARE(QByteArray::fromBase64(prefs("MainWindow")->GetASCII("MainWindowState").c_str()),
                 QByteArray("abc"));
        auto dm = prefs("DownloadManager");
        QCOMPARE(dm->GetASCII("Size"), std::string("300 200"));
        QCOMPARE(dm->GetGroup("Download0")->GetASCII("Url"),
                 std::string("https://example.invalid/b.zip"));
        QCOMPARE(dm->GetGroup("Download0")->GetBool("Done", true), false);
    }

    void onlyOnce()
    {
        seed(0);
        QVERIFY(import());
        seed(1);
        QVERIFY(!Gui::qtSettingsImportDue(false));
        QVERIFY(!import());
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string("31 47 801 603"));
        QCOMPARE(prefs("DownloadManager")->GetASCII("RemoveDownloadsPolicy"),
                 std::string("SuccessFullDownload"));
        QCOMPARE(prefs("DownloadManager")->GetGroup("Download0")->GetASCII("Url"),
                 std::string("https://example.invalid/a0-0.zip"));
    }

    void aParameterAlreadyThereWins()
    {
        seed(0);
        prefs("CacheDirectory")->SetASCII("LastCacheCheck", "2026-01-02");
        prefs("MainWindow")->SetASCII("Geometry", "1 2 3 4");
        prefs("MainWindow")->SetBool("StatusBar", true);
        prefs("DownloadManager")->SetASCII("RemoveDownloadsPolicy", "Never");
        QVERIFY(import());
        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string("2026-01-02"));
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string("1 2 3 4"));
        QCOMPARE(prefs("MainWindow")->GetBool("StatusBar", false), true);
        // what was not there is still taken
        QCOMPARE(prefs("MainWindow")->GetBool("Maximized", false), true);
        // the download manager's group had something: none of the old is taken
        QCOMPARE(prefs("DownloadManager")->GetASCII("RemoveDownloadsPolicy"), std::string("Never"));
        QVERIFY(!prefs("DownloadManager")->HasGroup("Download0"));
        QVERIFY(marker());
    }

    void notOnAMadeProfile()
    {
        seed(0);
        // The caller asks this before it makes the native stores, so on a
        // made profile they are not opened at all.
        QVERIFY(!Gui::qtSettingsImportDue(true));
        QVERIFY(!import(true));
        QVERIFY(!marker());
        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string());
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string());
        QVERIFY(prefs("DownloadManager")->IsEmpty());
    }

    void emptyStoresLeaveOnlyTheMarker()
    {
        QVERIFY(import());
        QVERIFY(marker());
        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string());
        QVERIFY(prefs("MainWindow")->IsEmpty());
        QVERIFY(prefs("DownloadManager")->IsEmpty());
    }

    void valuesThatDoNotDecodeAreLeftOut()
    {
        text(ownPath,
             QByteArray("[General]\nLastCacheCheck=not a date\n\n[") + qtGroup().toLatin1()
                 + "]\nSize=@Size(-1 -1)\nPosition=@Point(5 6)\nMaximized=perhaps\n");
        // a size without a position, and a download without its url
        text(namelessPath,
             "[downloadmanager]\nsize=nonsense\ndownload_0_location=/nowhere/c.zip\n");
        QVERIFY(import());
        QVERIFY(marker());
        QCOMPARE(prefs("CacheDirectory")->GetASCII("LastCacheCheck"), std::string());
        QCOMPARE(prefs("MainWindow")->GetASCII("Geometry"), std::string());
        // Qt's own rule for a string as a boolean, which the old reader had
        // too: false only for "", "0" and "false" -- so "perhaps" is true
        QCOMPARE(prefs("MainWindow")->GetBool("Maximized", false), true);
        QCOMPARE(prefs("DownloadManager")->GetASCII("Size"), std::string());
        QVERIFY(!prefs("DownloadManager")->HasGroup("Download0"));
    }

private:
    QTemporaryDir dir;
    QString ownPath;
    QString namelessPath;
};

QTEST_MAIN(testQtSettingsImport)
#include "QtSettingsImport.moc"
