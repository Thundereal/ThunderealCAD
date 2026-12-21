// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_GRAPHVIZPROGRAM_H
#define GUI_GRAPHVIZPROGRAM_H

#include <QDir>
#include <QStandardPaths>
#include <QString>
#include <QStringList>

namespace Gui
{

/** The Graphviz program \a name (dot, unflatten) to run (register 795).
 *
 * \a folder is the Graphviz setting (Preferences, Paths/Graphviz): set, the
 * program in it, found or not -- the folder the user named wins. Unset, the
 * application's own folder \a appDir first, where a conda package puts dot
 * and unflatten beside FreeCAD, then the PATH, then (Linux) /usr/bin, the
 * setting's old default there. Found nowhere, the bare name, which fails to
 * start and lets the caller ask for the folder.
 *
 * The setting unset was "/dot" on Windows and macOS, which is nowhere: every
 * dependency graph said "Graphviz not found", Graphviz installed or not.
 * Header only, on QtCore alone, so that a test needs neither Gui nor a
 * display (tests/src/Gui/GraphvizProgram.cpp).
 */
inline QString graphvizProgram(const QString& name, const QString& folder, const QString& appDir)
{
    if (!folder.isEmpty()) {
        return QDir(folder).filePath(name);
    }
    QString found;
    if (!appDir.isEmpty()) {
        found = QStandardPaths::findExecutable(name, QStringList(appDir));
    }
    if (found.isEmpty()) {
        found = QStandardPaths::findExecutable(name);
    }
#ifdef Q_OS_LINUX
    if (found.isEmpty()) {
        found = QStandardPaths::findExecutable(name, QStringList(QStringLiteral("/usr/bin")));
    }
#endif
    return found.isEmpty() ? name : found;
}

}  // namespace Gui

#endif  // GUI_GRAPHVIZPROGRAM_H
