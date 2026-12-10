/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei <realthunder.dev@gmail.com>             *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
 *   Library General Public License for more details.                      *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef FC_GUI_RENDERER_RENDERLOG_H
#define FC_GUI_RENDERER_RENDERLOG_H

// The renderer's own diagnostics, by severity. All three take printf
// arguments; the text carries its own line end, as printf's did.
//
//  FC_RENDER_LOG   narration: a view's size, a cache made, a first frame.
//                  Silent unless the "Renderer" log tag is raised:
//                  FreeCAD.setLogLevel('Renderer', 'Log').
//  FC_RENDER_WARN  something the picture loses: an effect left off, a
//  FC_RENDER_ERR   fallback taken, a transfer refused. Report view.
//
// These were raw printf()s to the process's stdout, so every view the
// renderer set up wrote to the terminal the user started from, past the
// console, the log file and the log levels alike (2026-12-10).
//
// Not for the prints a developer asked for by environment variable
// (FC_BGFX_DEBUG_*, FC_BGFX_DUMP_SCENE, FC_BGFX_SERVE_SCENE): those stay
// on stderr, where whoever set the variable is reading. Nor for the
// standalone viewer's own lines, nor the command-line tools.
//
// The standalone viewer has no console: warnings and errors go to
// stderr, the narration nowhere.

#include <cstdio>

#ifdef FC_RENDERER_STANDALONE

#  define FC_RENDER_LOG(...) do {} while (0)
#  define FC_RENDER_WARN(...) std::fprintf(stderr, __VA_ARGS__)
#  define FC_RENDER_ERR(...) std::fprintf(stderr, __VA_ARGS__)

#else

#include <cstdarg>
#include <string>
#include <Base/Console.h>

namespace Render {

inline Base::LogLevel &renderLogLevel()
{
    // no added line end: the text brings its own
    static Base::LogLevel level("Renderer", true, 0, false, false);
    return level;
}

#if defined(__GNUC__) || defined(__clang__)
__attribute__((format(printf, 1, 2)))
#endif
inline std::string renderLogText(const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    va_list again;
    va_copy(again, args);
    const int n = std::vsnprintf(nullptr, 0, fmt, args);
    va_end(args);
    std::string text;
    if (n > 0) {
        text.resize(size_t(n) + 1);
        std::vsnprintf(text.data(), text.size(), fmt, again);
        text.resize(size_t(n));
    }
    va_end(again);
    return text;
}

} // namespace Render

// The text is only formatted when the level lets it through.
#  define FC_RENDER_LOG(...) \
    _FC_PRINT(Render::renderLogLevel(), FC_LOGLEVEL_LOG, Log, \
              Render::renderLogText(__VA_ARGS__))
#  define FC_RENDER_WARN(...) \
    _FC_PRINT(Render::renderLogLevel(), FC_LOGLEVEL_WARN, Warning, \
              Render::renderLogText(__VA_ARGS__))
#  define FC_RENDER_ERR(...) \
    _FC_PRINT(Render::renderLogLevel(), FC_LOGLEVEL_ERR, Error, \
              Render::renderLogText(__VA_ARGS__))

#endif // FC_RENDERER_STANDALONE

#endif // FC_GUI_RENDERER_RENDERLOG_H
