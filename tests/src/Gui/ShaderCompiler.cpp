// SPDX-License-Identifier: LGPL-2.1-or-later

// Where the shader compiler is (register 1664,
// src/Gui/Renderer/ShaderCompiler.h): the one the environment names; else the
// one installed with the program; else the build tree's. On a computer that
// built the program the last always answers, so these use folders of their own.

#include <gtest/gtest.h>

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QTemporaryDir>

#include "Gui/Renderer/ShaderCompiler.h"

namespace
{

#ifdef Q_OS_WIN
const char* exeName = "shaderc.exe";
#else
const char* exeName = "shaderc";
#endif

class ShaderCompiler: public ::testing::Test
{
protected:
    void SetUp() override
    {
        ASSERT_TRUE(tmp.isValid());
        // as App::Application::getHomePath() gives it, with the slash
        home = tmp.filePath(QStringLiteral("home")) + QLatin1Char('/');
        exeFolder = tmp.filePath(QStringLiteral("exe"));
        builtIn = program(tmp.filePath(QStringLiteral("build")));
    }

    static QString program(const QString& folder)
    {
        return QDir(folder).filePath(QString::fromLatin1(exeName));
    }

    static void make(const QString& path)
    {
        ASSERT_TRUE(QDir().mkpath(QFileInfo(path).path()));
        QFile f(path);
        ASSERT_TRUE(f.open(QIODevice::WriteOnly));
    }

    Render::ShaderCompiler find(const QString& set = QString()) const
    {
        return Render::findShaderCompiler(set, home, exeFolder, builtIn);
    }

    // the same file, however the path is spelled
    static void expectFound(const Render::ShaderCompiler& found, const QString& path)
    {
        EXPECT_TRUE(found.error.isEmpty()) << found.error.toStdString();
        EXPECT_FALSE(found.program.isEmpty());
        EXPECT_EQ(QFileInfo(found.program).canonicalFilePath().toStdString(),
                  QFileInfo(path).canonicalFilePath().toStdString());
    }

    QTemporaryDir tmp;
    QString home;
    QString exeFolder;
    QString builtIn;
};

}  // namespace

TEST_F(ShaderCompiler, installedWithoutTheBuildTree)
{
    make(program(home + QStringLiteral("bin")));
    expectFound(find(), program(home + QStringLiteral("bin")));
}

TEST_F(ShaderCompiler, inAMacBundle)
{
    make(program(home + QStringLiteral("MacOS")));
    expectFound(find(), program(home + QStringLiteral("MacOS")));
}

TEST_F(ShaderCompiler, besideTheRunningProgram)
{
    make(program(exeFolder));
    expectFound(find(), program(exeFolder));
}

TEST_F(ShaderCompiler, theInstalledOneBeforeTheBuildTrees)
{
    make(program(home + QStringLiteral("bin")));
    make(builtIn);
    expectFound(find(), program(home + QStringLiteral("bin")));
}

TEST_F(ShaderCompiler, inABuildTreeTheBuildTrees)
{
    make(builtIn);
    expectFound(find(), builtIn);
}

TEST_F(ShaderCompiler, theOneNamedBeforeAll)
{
    const QString named = tmp.filePath(QStringLiteral("own/my-shaderc"));
    make(named);
    make(program(home + QStringLiteral("bin")));
    make(builtIn);
    expectFound(find(named), named);
}

TEST_F(ShaderCompiler, aNamedOneThatIsNotThereIsSaid)
{
    const QString named = tmp.filePath(QStringLiteral("own/my-shaderc"));
    make(program(home + QStringLiteral("bin")));
    const auto found = find(named);
    EXPECT_TRUE(found.program.isEmpty());
    EXPECT_TRUE(found.error.contains(named)) << found.error.toStdString();
    EXPECT_TRUE(found.error.contains(QStringLiteral("FC_BGFX_SHADERC")))
        << found.error.toStdString();
}

TEST_F(ShaderCompiler, aFolderOfTheNameIsNotTheProgram)
{
    ASSERT_TRUE(QDir().mkpath(program(home + QStringLiteral("bin"))));
    make(builtIn);
    expectFound(find(), builtIn);
}

TEST_F(ShaderCompiler, foundNowhereItSaysWhatIsMissingAndWhere)
{
    const auto found = find();
    EXPECT_TRUE(found.program.isEmpty());
    EXPECT_TRUE(found.error.contains(QStringLiteral("shader compiler")))
        << found.error.toStdString();
    for (const QString& place :
         {QDir(home).filePath(QStringLiteral("bin")), exeFolder, QFileInfo(builtIn).path()}) {
        EXPECT_TRUE(found.error.contains(QDir::toNativeSeparators(place)))
            << place.toStdString() << " is not in: " << found.error.toStdString();
    }
}
