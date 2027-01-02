// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef RENDERER_SHADERCOMPILER_H
#define RENDERER_SHADERCOMPILER_H

#include <QDir>
#include <QFileInfo>
#include <QString>
#include <QStringList>

#include <utility>

namespace Render
{

/// The shader compiler (shaderc) a shader given as source is compiled with,
/// or, program empty, why there is none
struct ShaderCompiler
{
    QString program;
    QString error;
};

/** Where the shader compiler is (register 1664).
 *
 * \a set is what the environment names (FC_BGFX_SHADERC): given, that one,
 * there or not -- what the user named wins. Else the one installed with the
 * program: in bin of the application's \a home, in MacOS of a Mac bundle's,
 * or beside the running program (\a exeFolder). Then \a builtIn, where the
 * build made it, which is there on the computer that built the program only;
 * a build tree has none in its bin, and is served by it.
 *
 * Header only, on QtCore alone, so that a test needs neither the renderer
 * nor a display (tests/src/Gui/ShaderCompiler.cpp).
 */
inline ShaderCompiler findShaderCompiler(const QString& set,
                                         const QString& home,
                                         const QString& exeFolder,
                                         const QString& builtIn)
{
    if (!set.isEmpty()) {
        if (QFileInfo(set).isFile()) {
            return {set, QString()};
        }
        return {QString(),
                QStringLiteral("the shader compiler FC_BGFX_SHADERC names is not there: %1")
                    .arg(set)};
    }
#ifdef Q_OS_WIN
    const QString name = QStringLiteral("shaderc.exe");
#else
    const QString name = QStringLiteral("shaderc");
#endif
    QStringList places;
    if (!home.isEmpty()) {
        places << QDir(home).filePath(QStringLiteral("bin/") + name)
               << QDir(home).filePath(QStringLiteral("MacOS/") + name);
    }
    if (!exeFolder.isEmpty()) {
        places << QDir(exeFolder).filePath(name);
    }
    if (!builtIn.isEmpty()) {
        places << builtIn;
    }
    QStringList looked;
    for (const QString& place : std::as_const(places)) {
        if (QFileInfo(place).isFile()) {
            return {place, QString()};
        }
        const QString folder = QDir::toNativeSeparators(QFileInfo(place).path());
        if (!looked.contains(folder)) {
            looked << folder;
        }
    }
    return {QString(),
            QStringLiteral("the shader compiler (%1), a program installed with this one, is "
                           "missing, and what needs it (effects, MaterialX materials, a "
                           "document's own shaders) is drawn without it. Looked in %2")
                .arg(name, looked.join(QStringLiteral(", ")))};
}

}  // namespace Render

#endif  // RENDERER_SHADERCOMPILER_H
