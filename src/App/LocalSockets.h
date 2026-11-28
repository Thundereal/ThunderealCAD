/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef APP_LOCAL_SOCKETS_H
#define APP_LOCAL_SOCKETS_H

#include <cstddef>
#include <string>

#include <FCGlobal.h>

namespace App
{

/** Where this process's helper processes are met: the sockets the worker
 * pool, its standing worker and the service helpers listen at
 * (docs/WorkerProcess.md sec 89).
 *
 * On Unix a QLocalServer given a bare name makes its socket file in the
 * system's temporary folder, and a socket's path is held to sun_path (108
 * bytes on Linux, 104 on macOS): a temporary folder past about 60 characters
 * left a session with no workers and no helpers, and nothing said. So the
 * sockets are made in a folder of their own, chosen once a process and
 * independent of TMPDIR and of FreeCAD's temporary path, and named by their
 * absolute path. On Windows the servers are named pipes: no file, no limit,
 * and the names stay bare.
 */
class AppExport LocalSockets
{
public:
    enum class Kind
    {
        Pool,     ///< thundereal-<pid>-<number>-<token>
        Standby,  ///< thundereal-<pid>-standby-<token>
        Service,  ///< thundereal-service-<pid>-<number>-<token>
    };

    /** The folder the sockets are made in, chosen at the first call:
     * - Linux and the BSDs, where XDG_RUNTIME_DIR is set: a "thundereal"
     *   folder in Qt's RuntimeLocation;
     * - otherwise, and on macOS, and when that one cannot be had or is too
     *   long: /tmp/thundereal-<uid>.
     * Each is made 0700 and then refused unless lstat() finds a directory,
     * not a symbolic link, owned by this user and open to no one else
     * (usableDirectory()). The second is a name anyone can tell beforehand
     * in a folder anyone can write to, so this is what keeps another user's
     * folder, or a link to one, from being taken. Empty, with `why`, when
     * neither will do; always empty on Windows. The first call also sweeps
     * what processes that are gone left there and in the temporary folder
     * (removeStale()).
     */
    static std::string directory(std::string* why = nullptr);

    /// The name of a socket of `kind`; `token`'s first 8 characters
    static std::string fileName(Kind kind, long pid, int number, const std::string& token);
    /// Whether `file` is named as fileName() names one, with its kind and pid
    static bool parse(const std::string& file, Kind* kind = nullptr, long* pid = nullptr);

    /** What QLocalServer::listen() is to be given for a socket of `kind`:
     * directory() and fileName() on Unix, fileName() on Windows. False,
     * with `why` naming the path and its length against pathLimit(), when
     * no folder can be had or the path would not fit.
     */
    static bool serverName(Kind kind,
                           long pid,
                           int number,
                           const std::string& token,
                           std::string& name,
                           std::string& why);

    /// The longest path a socket can have here: sun_path less its end; 0 on Windows
    static std::size_t pathLimit();
    /// The longest fileName() makes, with any pid and a five-digit number
    static std::size_t longestName();

    /** Whether `path` will do for the sockets, made 0700 first if `create`:
     * a directory, not a symbolic link, this user's, with no permission for
     * the group or others. `why` says what it is otherwise.
     */
    static bool usableDirectory(const std::string& path, bool create, std::string& why);

    /** directory()'s choice between `runtime` (empty for none) and
     * `fallback`, made afresh: for tests. A "thundereal" folder is made in
     * `runtime`; `fallback` is taken as it is.
     */
    static std::string choose(const std::string& runtime,
                              const std::string& fallback,
                              std::string* why = nullptr);

    /** The sockets in `folder` named by fileName(), of processes that are
     * gone (a crash, a kill: nothing ran to close them), removed: of pids
     * not alive and not this process's, socket files and not links. No
     * more than `limit` such names looked at. Returns how many were removed;
     * on Windows nothing is there and it is 0.
     */
    static int removeStale(const std::string& folder, int limit = 200);

    /// What a listen at `name` that failed with `error` is said as: the
    /// path, its length against pathLimit(), and Qt's error
    static std::string cannotListen(const std::string& name, const std::string& error);

    /** A socket of `kind` that cannot be listened at, said once a process
     * for each kind, as a warning: what is lost and `why`.
     */
    static void sayCannotListen(Kind kind, const std::string& why);
};

}  // namespace App

#endif  // APP_LOCAL_SOCKETS_H
