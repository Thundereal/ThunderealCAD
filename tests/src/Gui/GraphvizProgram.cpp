// SPDX-License-Identifier: LGPL-2.1-or-later

// Which Graphviz program the dependency graph runs (register 795,
// src/Gui/GraphvizProgram.h): a set folder wins; unset, the application's
// own folder, then the PATH.

#include <gtest/gtest.h>

#include <QByteArray>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QTemporaryDir>

#include "Gui/GraphvizProgram.h"

namespace
{

#ifdef Q_OS_WIN
const char* exeName = "dot.exe";
#else
const char* exeName = "dot";
#endif

// An empty file that passes for the program: on Windows by its extension,
// elsewhere by its execute bit
void makeProgram(const QString& dir)
{
    QDir().mkpath(dir);
    QFile f(QDir(dir).filePath(QString::fromLatin1(exeName)));
    ASSERT_TRUE(f.open(QIODevice::WriteOnly));
    f.close();
    f.setPermissions(f.permissions() | QFileDevice::ExeOwner | QFileDevice::ExeUser);
}

QString dirOf(const QString& program)
{
    return QFileInfo(program).absoluteDir().canonicalPath();
}

class GraphvizProgram: public ::testing::Test
{
protected:
    void SetUp() override
    {
        ASSERT_TRUE(tmp.isValid());
        appDir = tmp.filePath(QStringLiteral("app"));
        pathDir = tmp.filePath(QStringLiteral("path"));
        QDir().mkpath(appDir);
        QDir().mkpath(pathDir);
        oldPath = qgetenv("PATH");
        qputenv("PATH", QDir::toNativeSeparators(pathDir).toLocal8Bit());
    }
    void TearDown() override
    {
        qputenv("PATH", oldPath);
    }
    QString canonical(const QString& dir) const
    {
        return QDir(dir).canonicalPath();
    }

    QTemporaryDir tmp;
    QString appDir;
    QString pathDir;
    QByteArray oldPath;
};

}  // namespace

TEST_F(GraphvizProgram, unsetTakesTheApplicationsFolderFirst)
{
    makeProgram(appDir);
    makeProgram(pathDir);
    QString found = Gui::graphvizProgram(QStringLiteral("dot"), QString(), appDir);
    EXPECT_EQ(dirOf(found), canonical(appDir)) << found.toStdString();
}

TEST_F(GraphvizProgram, unsetTakesThePathWhenTheApplicationsFolderHasNone)
{
    makeProgram(pathDir);
    QString found = Gui::graphvizProgram(QStringLiteral("dot"), QString(), appDir);
    EXPECT_EQ(dirOf(found), canonical(pathDir)) << found.toStdString();
}

TEST_F(GraphvizProgram, aSetFolderWinsOverBoth)
{
    makeProgram(appDir);
    makeProgram(pathDir);
    QString folder = tmp.filePath(QStringLiteral("named"));
    QDir().mkpath(folder);
    // the folder named has no Graphviz: still the one used, so that the
    // start fails and the user is asked, as before
    QString found = Gui::graphvizProgram(QStringLiteral("dot"), folder, appDir);
    EXPECT_EQ(found, QDir(folder).filePath(QStringLiteral("dot")));
}

TEST_F(GraphvizProgram, foundNowhereIsTheBareName)
{
#ifdef Q_OS_LINUX
    if (QFileInfo::exists(QStringLiteral("/usr/bin/dot"))) {
        GTEST_SKIP() << "/usr/bin has a dot: the Linux fallback finds it";
    }
#endif
    QString found = Gui::graphvizProgram(QStringLiteral("dot"), QString(), appDir);
    EXPECT_EQ(found, QStringLiteral("dot"));
}
