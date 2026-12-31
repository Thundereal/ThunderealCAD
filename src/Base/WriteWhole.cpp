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


#include "PreCompiled.h"

#include <vector>

#include <boost/filesystem.hpp>

#ifdef FC_OS_WIN32
#include <windows.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

#include "Exception.h"
#include "Stream.h"
#include "WriteWhole.h"

namespace
{
/// \a written in the place of \a file, which has its rights and owner after as
/// before; false, with nothing changed, where that cannot be
bool replaceFile(const Base::FileInfo& file, const Base::FileInfo& written)
{
#ifdef FC_OS_WIN32
    // Its rights, its attributes and what else is kept with it stay
    return ::ReplaceFileW(file.toStdWString().c_str(), written.toStdWString().c_str(), nullptr, 0,
                          nullptr, nullptr)
        != 0;
#else
    struct stat was {};
    struct stat now {};
    if (::stat(file.filePath().c_str(), &was) != 0
        || ::stat(written.filePath().c_str(), &now) != 0) {
        return false;
    }
    // Another's file, or one of several names: written over, not replaced
    if (was.st_uid != now.st_uid || was.st_nlink != 1) {
        return false;
    }
    if (was.st_gid != now.st_gid
        && ::chown(written.filePath().c_str(), static_cast<uid_t>(-1), was.st_gid) != 0) {
        return false;
    }
    return ::chmod(written.filePath().c_str(), was.st_mode & 07777) == 0
        && ::rename(written.filePath().c_str(), file.filePath().c_str()) == 0;
#endif
}

enum class Put
{
    Done,
    /// Not touched: it is as it was
    Refused,
    /// Begun and not finished: what it was is gone
    Broken,
};

/// What \a written holds into \a file
Put writeOver(const Base::FileInfo& file, const Base::FileInfo& written)
{
    Base::ifstream in(written, std::ios::in | std::ios::binary);
    if (!in) {
        return Put::Refused;
    }
    // Opened to write without emptying it first: a file that cannot be is left
    // as it was
    if (!Base::ofstream(file, std::ios::in | std::ios::out | std::ios::binary)) {
        return Put::Refused;
    }
    Base::ofstream out(file, std::ios::out | std::ios::binary | std::ios::trunc);
    if (written.size() > 0) {
        // of nothing it fails, though nothing is to be done
        out << in.rdbuf();
    }
    in.close();
    out.close();
    if (!in || !out) {
        return Put::Broken;
    }
    // A copy that stops part way is no error to the stream with GCC's library,
    // which still reads as good after the close: what the disk has is asked
    // -- and that it is there at all; what is no file, as a pipe, has no size
    if ((!file.exists() || file.isFile()) && file.size() != written.size()) {
        return Put::Broken;
    }
    return Put::Done;
}

/// \a written put where \a target is or is to be; it is gone from where it was
/// if that is done
Put put(const Base::FileInfo& target, Base::FileInfo written)
{
    if (!target.exists()) {
        return written.renameFile(target.filePath().c_str()) ? Put::Done : Put::Refused;
    }
    if (replaceFile(target, written)) {
        return Put::Done;
    }
    const Put how = writeOver(target, written);
    if (how == Put::Done) {
        written.deleteFile();
    }
    return how;
}

/// \a file, or what it leads to if it is a link; refused if it cannot be written
Base::FileInfo targetOf(const Base::FileInfo& file)
{
    Base::FileInfo target(file);
    boost::system::error_code ec;
    const boost::filesystem::path path = Base::FileInfo::stringToPath(file.filePath());
    if (boost::filesystem::is_symlink(path, ec)) {
        const boost::filesystem::path real = boost::filesystem::weakly_canonical(path, ec);
        if (!ec) {
            target.setFile(Base::FileInfo::pathToString(real));
        }
    }
    if (target.exists() && !target.isWritable()) {
        THROWM(Base::FileException, "Cannot open file: ", file);
    }
    return target;
}

/// A name beside \a target nothing has; empty where the folder takes no new file
/// and \a target is there to be written itself
std::string beside(const Base::FileInfo& target, const Base::FileInfo& file)
{
    try {
        return Base::FileInfo::getTempFileName(target.fileName().c_str(),
                                               target.dirPath().c_str());
    }
    catch (const Base::FileException&) {
        if (!target.exists()) {
            THROWM(Base::FileException, "Cannot open file: ", file);
        }
        return {};
    }
}

/// What was written and not put in place, removed however it ends, unless it is
/// all there is
struct Remove
{
    Base::FileInfo left;
    bool keep = false;
    explicit Remove(const std::string& name)
        : left(name)
    {}
    /// \a written put where \a target is, or an exception that says how it is;
    /// \a file is what was asked for
    void put(const Base::FileInfo& target,
             const Base::FileInfo& written,
             const Base::FileInfo& file)
    {
        switch (::put(target, written)) {
            case Put::Done:
                return;
            case Put::Refused:
                THROWM(Base::FileException, "Cannot replace file: ", file);
            case Put::Broken:
                keep = true;
                const std::string why = "Writing over the file failed half way. The export is in "
                    + written.filePath() + ", not in: ";
                THROWM(Base::FileException, why.c_str(), file);
        }
    }
    ~Remove()
    {
        if (keep) {
            return;
        }
        if (left.isDir()) {
            left.deleteDirectoryRecursive();
        }
        else if (left.exists()) {
            left.deleteFile();
        }
    }
    Remove(const Remove&) = delete;
    Remove& operator=(const Remove&) = delete;
};
}  // namespace

void Base::writeWhole(const FileInfo& file,
                      const std::function<void(const std::string& path)>& write)
{
    const FileInfo target = targetOf(file);
    const std::string name = beside(target, file);
    if (name.empty()) {
        write(target.filePath());
        return;
    }
    Remove remove(name);
    write(name);
    const FileInfo written(name);
    if (!written.exists()) {
        THROWM(FileException, "Nothing was written: ", file);
    }
    remove.put(target, written, file);
}

void Base::writeWholeWithOthers(const FileInfo& file,
                                const std::function<void(const std::string& path)>& write)
{
    namespace fs = boost::filesystem;

    const FileInfo target = targetOf(file);
    const std::string name = beside(target, file);
    const FileInfo folder(name);
    if (name.empty() || !folder.createDirectory()) {
        write(target.filePath());
        return;
    }
    Remove remove(name);
    const FileInfo written(name + "/" + target.fileName());
    write(written.filePath());
    if (!written.exists()) {
        THROWM(FileException, "Nothing was written: ", file);
    }

    const fs::path from = FileInfo::stringToPath(name);
    const fs::path to = FileInfo::stringToPath(target.dirPath());
    const fs::path itself = FileInfo::stringToPath(written.filePath());
    std::vector<fs::path> others;
    for (fs::recursive_directory_iterator it(from), end; it != end; ++it) {
        const fs::path place = to / fs::relative(it->path(), from);
        if (fs::is_directory(it->path())) {
            fs::create_directories(place);
        }
        else if (!fs::equivalent(it->path(), itself)) {
            others.push_back(it->path());
        }
    }
    for (const fs::path& other : others) {
        const FileInfo place(FileInfo::pathToString(to / fs::relative(other, from)));
        remove.put(targetOf(place), FileInfo(FileInfo::pathToString(other)), place);
    }
    remove.put(target, written, file);
}
