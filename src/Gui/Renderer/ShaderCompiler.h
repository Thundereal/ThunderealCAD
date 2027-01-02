// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef RENDERER_SHADERCOMPILER_H
#define RENDERER_SHADERCOMPILER_H

#include <QFileInfo>
#include <QString>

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
 * there or not. Else \a builtIn, the place the build gave it.
 *
 * Header only, on QtCore alone, so that a test needs neither the renderer
 * nor a display (tests/src/Gui/ShaderCompiler.cpp).
 */
inline ShaderCompiler findShaderCompiler(const QString& set,
                                         const QString& /*home*/,
                                         const QString& /*exeFolder*/,
                                         const QString& builtIn)
{
    const QString place = set.isEmpty() ? builtIn : set;
    if (!place.isEmpty() && QFileInfo(place).isFile()) {
        return {place, QString()};
    }
    return {QString(),
            QStringLiteral("shaderc not found (%1)")
                .arg(place.isEmpty() ? QStringLiteral("set FC_BGFX_SHADERC") : place)};
}

}  // namespace Render

#endif  // RENDERER_SHADERCOMPILER_H
