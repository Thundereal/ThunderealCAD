/***************************************************************************
 *   Copyright (c) 2026 FreeCAD contributors                               *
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

#include <atomic>

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <limits>
#include <memory>
#include <mutex>
#include <numeric>
#include <system_error>
#include <sstream>
#include <thread>
#include <tuple>
#include <utility>

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>

#include <zlib.h>
#ifdef FC_HAVE_ZSTD
# include <zstd.h>
#endif

#include <cstdio>
#include <cstdlib>
#ifdef _WIN32
# include <io.h>
# include <windows.h>
#else
# include <fcntl.h>
# include <unistd.h>
#endif

#include <Base/Console.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Tools.h>
#include <Base/Writer.h>
#include <Base/Exception.h>
#include <Base/InnerName.h>
#include <Base/FileInfo.h>
#include <Base/Uuid.h>

#include "Application.h"
#include "CrashRecovery.h"
#include "Document.h"
#include "FileBlobManager.h"
#include "FileElsewhere.h"
#include "FileHistory.h"
#include "Document.h"
#include "DocumentObject.h"
#include "DocumentParams.h"
#include "PropertyFile.h"
#include "PropertyHistory.h"
#include "private/Unpack.h"
#include "Sentence.h"
#include <Base/Parameter.h>

FC_LOG_LEVEL_INIT("App", true, 2, true)

using namespace App;

// ---------------------------------------------------------------------------
// BlobArchive
// ---------------------------------------------------------------------------

namespace App
{

/// A zip member as an archive stores it: the compressed bytes, and what the
/// headers say about them.
struct BlobRawMember
{
    std::string name;
    int method {0};
    uint32_t crc {0};
    uint64_t size {0};
    std::string data;
};

/** A zip file read through its own central directory: a segment of the pack
 * store (docs/FileBlobsManager.md sec 15.7), or a document archive being split
 * into segments on open (sec 15.10).
 *
 * Restoring a blob as a file of its own costs a file create, and on a
 * filesystem watched by endpoint protection that is where a large document's
 * open goes: MiSTer.FCStd's 5401 entries took 51 s to write out on a managed
 * Windows laptop once every other round trip was gone (sec 14). So content
 * stays inside a few zip files until something needs a real file.
 *
 * One handle serves every read, since opening a file is itself a round trip
 * the monitor charges for. It is closed around anything that moves or deletes
 * the transient directory -- Windows refuses either while a file inside is
 * open -- and opened again by the next read.
 */
/** A file read at offsets, opened so that it does not stand in the way of
 * its deletion or its renaming: what another process reads -- a worker, a
 * segment of this process's store (docs/WorkerProcess.md sec 3) -- the store
 * may rewrite as a newer generation and delete. POSIX lets it; on Windows a
 * file opened without FILE_SHARE_DELETE refuses both until it is closed,
 * which a C++ stream there never shares (docs/WorkerProcess.md sec 47).
 */
class SharedReadFile
{
public:
    SharedReadFile() = default;
    ~SharedReadFile()
    {
        close();
    }
    SharedReadFile(const SharedReadFile&) = delete;
    SharedReadFile& operator=(const SharedReadFile&) = delete;

    bool open(const std::string& path)
    {
        close();
#ifdef _WIN32
        _handle = ::CreateFileW(Base::FileInfo(path).toStdWString().c_str(), GENERIC_READ,
                                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        return _handle != INVALID_HANDLE_VALUE;
#else
        _fd = ::open(path.c_str(), O_RDONLY);
        return _fd >= 0;
#endif
    }

    bool isOpen() const
    {
#ifdef _WIN32
        return _handle != INVALID_HANDLE_VALUE;
#else
        return _fd >= 0;
#endif
    }

    void close()
    {
#ifdef _WIN32
        if (_handle != INVALID_HANDLE_VALUE) {
            ::CloseHandle(_handle);
            _handle = INVALID_HANDLE_VALUE;
        }
#else
        if (_fd >= 0) {
            ::close(_fd);
            _fd = -1;
        }
#endif
    }

    /// Its size, -1 when it cannot be told
    int64_t size() const
    {
#ifdef _WIN32
        LARGE_INTEGER n;
        return ::GetFileSizeEx(_handle, &n) ? static_cast<int64_t>(n.QuadPart) : -1;
#else
        const off_t end = ::lseek(_fd, 0, SEEK_END);
        return end < 0 ? -1 : static_cast<int64_t>(end);
#endif
    }

    /// All of `size` bytes at `offset`, or false
    bool readAt(uint64_t offset, char* data, std::size_t size) const
    {
        while (size > 0) {
#ifdef _WIN32
            OVERLAPPED at {};
            at.Offset = static_cast<DWORD>(offset & 0xFFFFFFFFu);
            at.OffsetHigh = static_cast<DWORD>(offset >> 32);
            DWORD got = 0;
            const DWORD want = static_cast<DWORD>(std::min<std::size_t>(size, 1u << 30));
            if (!::ReadFile(_handle, data, want, &got, &at) || got == 0) {
                return false;
            }
#else
            const ssize_t got = ::pread(_fd, data, size, static_cast<off_t>(offset));
            if (got <= 0) {
                if (got < 0 && errno == EINTR) {
                    continue;
                }
                return false;
            }
#endif
            data += got;
            offset += static_cast<uint64_t>(got);
            size -= static_cast<std::size_t>(got);
        }
        return true;
    }

private:
#ifdef _WIN32
    HANDLE _handle {INVALID_HANDLE_VALUE};
#else
    int _fd {-1};
#endif
};

class BlobArchive
{
public:
    struct Entry
    {
        std::string name;
        uint64_t headerOffset {0};
        uint64_t compressedSize {0};
        uint64_t size {0};
        uint16_t method {0};
        uint32_t crc {0};
    };

    /// Index the central directory. Throws Base::FileException when the file
    /// is not a zip archive this can read. An \a owned file is the store's
    /// and is deleted with this object; a document being opened is not.
    BlobArchive(const std::string& path, bool owned);
    /// Deletes an owned file: nothing refers to its content any more.
    ~BlobArchive();

    BlobArchive(const BlobArchive&) = delete;
    BlobArchive& operator=(const BlobArchive&) = delete;

    const std::vector<Entry>& entries() const { return _entries; }
    std::string path() const;
    /// Follow the copy after the transient directory has moved.
    void setPath(const std::string& path);
    /// Content of one entry, decoded. False, and \a bytes empty, on failure.
    bool read(std::size_t index, std::string& bytes);
    /// One entry as stored, not decoded: what a raw copy writes.
    bool readRaw(std::size_t index, BlobRawMember& member);
    /// Let go of the file handle; the next read opens it again.
    void close();

private:
    bool open();
    bool readAt(uint64_t offset, char* data, std::size_t size);
    void index();

    mutable std::mutex _mutex;
    std::string _path;
    std::vector<Entry> _entries;
    SharedReadFile _file;
    bool _owned {true};
};

}  // namespace App

namespace
{
uint16_t le16(const unsigned char* p)
{
    return static_cast<uint16_t>(p[0] | (p[1] << 8));
}

uint32_t le32(const unsigned char* p)
{
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16)
        | (uint32_t(p[3]) << 24);
}

uint64_t le64(const unsigned char* p)
{
    return uint64_t(le32(p)) | (uint64_t(le32(p + 4)) << 32);
}
}  // namespace

namespace
{
constexpr int zipStored = 0;
constexpr int zipDeflate = 8;
constexpr int zipZstd = 93;
/// The most members a segment holds: past it a zip needs zip64 records,
/// which a segment never writes.
constexpr std::size_t segmentMaxMembers = 65535;

void put16(std::string& out, uint32_t value)
{
    out.push_back(static_cast<char>(value & 0xFF));
    out.push_back(static_cast<char>((value >> 8) & 0xFF));
}

void put32(std::string& out, uint32_t value)
{
    put16(out, value & 0xFFFF);
    put16(out, value >> 16);
}

/// The content hash a segment member is named by: its name up to the
/// extension.
std::string memberHash(const std::string& name)
{
    return name.substr(0, name.find('.'));
}

/// A file the store writes, flushed to the disk before it is closed.
class SegmentWriter
{
public:
    explicit SegmentWriter(const std::string& path)
        : _path(path)
    {
#ifdef _WIN32
        _file = _wfopen(Base::FileInfo(path).toStdWString().c_str(), L"wb");
#else
        _file = std::fopen(path.c_str(), "wb");
#endif
    }

    ~SegmentWriter()
    {
        if (_file) {
            std::fclose(_file);
            Base::FileInfo(_path).deleteFile();
        }
    }

    SegmentWriter(const SegmentWriter&) = delete;
    SegmentWriter& operator=(const SegmentWriter&) = delete;

    bool ok() const { return _file && _ok; }
    std::size_t count() const { return _count; }

    void add(const BlobRawMember& member)
    {
        if (!ok()) {
            return;
        }
        // No data descriptors, sizes in the local header: a segment whose
        // central directory is lost can still be rebuilt by a scan (15.7).
        // One fixed timestamp, 1980-01-01, so the same members make the same
        // bytes.
        const uint32_t version = member.method == zipZstd ? 63 : 20;
        std::string header;
        put32(header, 0x04034b50u);
        put16(header, version);
        put16(header, 0);
        put16(header, static_cast<uint32_t>(member.method));
        put16(header, 0);
        put16(header, 0x21);
        put32(header, member.crc);
        put32(header, static_cast<uint32_t>(member.data.size()));
        put32(header, static_cast<uint32_t>(member.size));
        put16(header, static_cast<uint32_t>(member.name.size()));
        put16(header, 0);
        header += member.name;

        put32(_directory, 0x02014b50u);
        put16(_directory, version);
        put16(_directory, version);
        put16(_directory, 0);
        put16(_directory, static_cast<uint32_t>(member.method));
        put16(_directory, 0);
        put16(_directory, 0x21);
        put32(_directory, member.crc);
        put32(_directory, static_cast<uint32_t>(member.data.size()));
        put32(_directory, static_cast<uint32_t>(member.size));
        put16(_directory, static_cast<uint32_t>(member.name.size()));
        put16(_directory, 0);
        put16(_directory, 0);
        put16(_directory, 0);
        put16(_directory, 0);
        put32(_directory, 0);
        put32(_directory, static_cast<uint32_t>(_offset));
        _directory += member.name;

        write(header);
        write(member.data);
        ++_count;
    }

    /// Central directory, then flush to the disk and close. False leaves
    /// nothing behind.
    bool finish()
    {
        if (!ok()) {
            return false;
        }
        const uint64_t start = _offset;
        write(_directory);
        std::string end;
        put32(end, 0x06054b50u);
        put16(end, 0);
        put16(end, 0);
        put16(end, static_cast<uint32_t>(_count));
        put16(end, static_cast<uint32_t>(_count));
        put32(end, static_cast<uint32_t>(_directory.size()));
        put32(end, static_cast<uint32_t>(start));
        put16(end, 0);
        write(end);
        if (_ok && std::fflush(_file) != 0) {
            _ok = false;
        }
#ifdef _WIN32
        if (_ok && _commit(_fileno(_file)) != 0) {
            _ok = false;
        }
#else
        if (_ok && ::fsync(fileno(_file)) != 0) {
            _ok = false;
        }
#endif
        const bool closed = std::fclose(_file) == 0;
        _file = nullptr;
        if (!_ok || !closed) {
            Base::FileInfo(_path).deleteFile();
            return false;
        }
        return true;
    }

private:
    void write(const std::string& bytes)
    {
        if (_ok && !bytes.empty()
            && std::fwrite(bytes.data(), 1, bytes.size(), _file) != bytes.size()) {
            _ok = false;
        }
        _offset += bytes.size();
    }

    std::string _path;
    std::FILE* _file {nullptr};
    std::string _directory;
    uint64_t _offset {0};
    std::size_t _count {0};
    bool _ok {true};
};

/** Make a new file's directory entry durable, where that is a separate step.
 *
 * On Windows the flush of the file itself covers it.
 */
void syncDirectoryOf(const std::string& path)
{
#ifndef _WIN32
    const std::string dir = Base::FileInfo(path).dirPath();
    const int fd = ::open(dir.c_str(), O_RDONLY);
    if (fd >= 0) {
        ::fsync(fd);
        ::close(fd);
    }
#else
    (void)path;
#endif
}
}  // namespace

namespace App
{
/// Decode a member's bytes, whatever its method. False, \a bytes empty, when
/// the method is not one this build reads or the bytes are corrupt.
bool decodeMember(const BlobRawMember& member, std::string& bytes)
{
    bytes.clear();
    if (member.size > std::numeric_limits<std::size_t>::max() / 2) {
        return false;
    }
    if (member.method == zipStored) {
        if (member.data.size() != member.size) {
            return false;
        }
        bytes = member.data;
        return true;
    }
    if (member.method == zipDeflate) {
        if (member.size > std::numeric_limits<uInt>::max()
            || member.data.size() > std::numeric_limits<uInt>::max()) {
            return false;
        }
        bytes.resize(nextRoom(0, member.size));
        z_stream stream {};
        if (inflateInit2(&stream, -MAX_WBITS) != Z_OK) {
            bytes.clear();
            return false;
        }
        stream.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(member.data.data()));
        stream.avail_in = static_cast<uInt>(member.data.size());
        stream.next_out = reinterpret_cast<Bytef*>(bytes.data());
        stream.avail_out = static_cast<uInt>(bytes.size());
        int result = inflate(&stream, Z_FINISH);
        std::size_t have = bytes.size() - stream.avail_out;
        while (result == Z_BUF_ERROR && stream.avail_out == 0 && have < member.size) {
            bytes.resize(nextRoom(have, member.size));
            stream.next_out = reinterpret_cast<Bytef*>(bytes.data() + have);
            stream.avail_out = static_cast<uInt>(bytes.size() - have);
            result = inflate(&stream, Z_FINISH);
            have = bytes.size() - stream.avail_out;
        }
        const bool done = result == Z_STREAM_END && have == member.size;
        inflateEnd(&stream);
        if (!done) {
            bytes.clear();
        }
        return done;
    }
#ifdef FC_HAVE_ZSTD
    if (member.method == zipZstd) {
        if (!unpackZstd(member.data, member.size, bytes) || bytes.size() != member.size) {
            bytes.clear();
            return false;
        }
        return true;
    }
#endif
    return false;
}

/// Compress content into a member named \a name: zstd at level 3 where the
/// build has it (sec 15.7), else deflate. `portable`: deflate at its fastest
/// level, which any zip tool reads (docs/TransactionLogJournal.md sec 38.10).
std::shared_ptr<BlobRawMember> encodeMember(const std::string& bytes, const std::string& name,
                                            bool portable = false)
{
    auto member = std::make_shared<BlobRawMember>();
    member->name = name;
    member->size = bytes.size();
    member->crc = static_cast<uint32_t>(
        crc32(0L, reinterpret_cast<const Bytef*>(bytes.data()), static_cast<uInt>(bytes.size())));
#ifdef FC_HAVE_ZSTD
    if (!portable) {
        member->data.resize(ZSTD_compressBound(bytes.size()));
        const size_t n = ZSTD_compress(member->data.data(), member->data.size(), bytes.data(),
                                       bytes.size(), 3);
        if (!ZSTD_isError(n)) {
            member->data.resize(n);
            member->method = zipZstd;
            return member;
        }
    }
#endif
    uLongf bound = compressBound(static_cast<uLong>(bytes.size()));
    member->data.resize(bound);
    z_stream stream {};
    // Level 1 when asked for: 5 times faster to take in than the default and
    // 5% larger, close to zstd's speed (sec 38.10).
    deflateInit2(&stream, portable ? Z_BEST_SPEED : Z_DEFAULT_COMPRESSION, Z_DEFLATED, -MAX_WBITS,
                 8, Z_DEFAULT_STRATEGY);
    stream.next_in = reinterpret_cast<Bytef*>(const_cast<char*>(bytes.data()));
    stream.avail_in = static_cast<uInt>(bytes.size());
    stream.next_out = reinterpret_cast<Bytef*>(member->data.data());
    stream.avail_out = static_cast<uInt>(member->data.size());
    deflate(&stream, Z_FINISH);
    member->data.resize(stream.total_out);
    deflateEnd(&stream);
    member->method = zipDeflate;
    return member;
}
}  // namespace App

BlobArchive::BlobArchive(const std::string& path, bool owned)
    : _path(path)
    , _owned(owned)
{
    if (!open()) {
        THROWM(Base::FileException, "Cannot open archive copy", path.c_str());
    }
    index();
}

BlobArchive::~BlobArchive()
{
    close();
    if (!_owned) {
        return;
    }
    // Where it cannot be deleted -- on Windows, a file someone else has open
    // -- it is left, and the next open of the store deletes it (sec 15.7).
    Base::FileInfo fi(_path);
    if (fi.exists()) {
        fi.setPermissions(Base::FileInfo::ReadWrite);
        fi.deleteFile();
    }
}

void BlobArchive::index()
{
    // Read here rather than through zipios: all this needs is where each entry
    // is and how it is stored, and zipios' ZipFile does not read zip64, which
    // an archive past 4 GB has to be.
    const int64_t size = _file.size();
    if (size < 0) {
        THROWM(Base::FileException, "Cannot tell the size of archive", _path.c_str());
    }
    const uint64_t fileSize = static_cast<uint64_t>(size);
    const uint64_t tail = std::min<uint64_t>(fileSize, 22u + 65535u);
    if (tail < 22) {
        THROWM(Base::FileException, "Not a zip archive", _path.c_str());
    }
    std::vector<unsigned char> buf(static_cast<std::size_t>(tail));
    if (!readAt(fileSize - tail, reinterpret_cast<char*>(buf.data()), buf.size())) {
        THROWM(Base::FileException, "Cannot read the end of archive", _path.c_str());
    }
    // The last end-of-directory signature: the comment behind it may hold
    // anything, including something that looks like one.
    std::size_t eocd = std::string::npos;
    for (std::size_t i = buf.size() - 22 + 1; i-- > 0;) {
        if (le32(&buf[i]) == 0x06054b50u) {
            eocd = i;
            break;
        }
    }
    if (eocd == std::string::npos) {
        THROWM(Base::FileException, "No zip central directory", _path.c_str());
    }
    uint64_t count = le16(&buf[eocd + 10]);
    uint64_t cdSize = le32(&buf[eocd + 12]);
    uint64_t cdOffset = le32(&buf[eocd + 16]);
    if (count == 0xFFFFu || cdSize == 0xFFFFFFFFu || cdOffset == 0xFFFFFFFFu) {
        // zip64: the real numbers are in a record the locator points at, and
        // the locator sits right in front of the end-of-directory record.
        const uint64_t eocdAt = fileSize - tail + eocd;
        unsigned char locator[20];
        unsigned char record[56];
        if (eocdAt < sizeof(locator)
            || !readAt(eocdAt - sizeof(locator), reinterpret_cast<char*>(locator), sizeof(locator))
            || le32(locator) != 0x07064b50u
            || !readAt(le64(locator + 8), reinterpret_cast<char*>(record), sizeof(record))
            || le32(record) != 0x06064b50u) {
            THROWM(Base::FileException, "Unreadable zip64 directory", _path.c_str());
        }
        count = le64(record + 32);
        cdSize = le64(record + 40);
        cdOffset = le64(record + 48);
    }
    if (cdOffset > fileSize || cdSize > fileSize - cdOffset) {
        THROWM(Base::FileException, "Zip central directory out of range", _path.c_str());
    }

    std::vector<unsigned char> cd(static_cast<std::size_t>(cdSize));
    if (!cd.empty() && !readAt(cdOffset, reinterpret_cast<char*>(cd.data()), cd.size())) {
        THROWM(Base::FileException, "Cannot read zip central directory", _path.c_str());
    }
    _entries.reserve(static_cast<std::size_t>(std::min<uint64_t>(count, cd.size() / 46)));
    std::size_t pos = 0;
    while (pos + 46 <= cd.size() && le32(&cd[pos]) == 0x02014b50u) {
        const unsigned char* header = &cd[pos];
        const std::size_t nameLen = le16(header + 28);
        const std::size_t extraLen = le16(header + 30);
        const std::size_t commentLen = le16(header + 32);
        if (pos + 46 + nameLen + extraLen + commentLen > cd.size()) {
            break;
        }
        Entry entry;
        entry.method = le16(header + 10);
        entry.crc = le32(header + 16);
        entry.compressedSize = le32(header + 20);
        entry.size = le32(header + 24);
        entry.headerOffset = le32(header + 42);
        entry.name.assign(reinterpret_cast<const char*>(header + 46), nameLen);
        // zip64 extended information carries, in this order, whichever of
        // the three 32-bit fields above are saturated -- and only those.
        const unsigned char* extra = header + 46 + nameLen;
        const unsigned char* extraEnd = extra + extraLen;
        while (extra + 4 <= extraEnd) {
            const uint16_t id = le16(extra);
            const uint16_t len = le16(extra + 2);
            const unsigned char* field = extra + 4;
            if (field + len > extraEnd) {
                break;
            }
            if (id == 0x0001) {
                const unsigned char* value = field;
                const unsigned char* valueEnd = field + len;
                for (uint64_t* slot : {&entry.size, &entry.compressedSize, &entry.headerOffset}) {
                    if (*slot == 0xFFFFFFFFu && value + 8 <= valueEnd) {
                        *slot = le64(value);
                        value += 8;
                    }
                }
            }
            extra = field + len;
        }
        _entries.push_back(std::move(entry));
        pos += 46 + nameLen + extraLen + commentLen;
    }
}

std::string BlobArchive::path() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _path;
}

void BlobArchive::setPath(const std::string& path)
{
    std::lock_guard<std::mutex> guard(_mutex);
    _file.close();
    _path = path;
}

void BlobArchive::close()
{
    std::lock_guard<std::mutex> guard(_mutex);
    _file.close();
}

bool BlobArchive::open()
{
    if (_file.isOpen()) {
        return true;
    }
    return _file.open(_path);
}

bool BlobArchive::readAt(uint64_t offset, char* data, std::size_t size)
{
    return _file.readAt(offset, data, size);
}

bool BlobArchive::readRaw(std::size_t index, BlobRawMember& member)
{
    member.data.clear();
    std::lock_guard<std::mutex> guard(_mutex);
    if (index >= _entries.size() || !open()) {
        return false;
    }
    const Entry& entry = _entries[index];
    unsigned char local[30];
    if (!readAt(entry.headerOffset, reinterpret_cast<char*>(local), sizeof(local))
        || le32(local) != 0x04034b50u) {
        return false;
    }
    // The local header's own name and extra lengths, which the format lets
    // differ from the central directory's.
    const uint64_t data = entry.headerOffset + sizeof(local) + le16(local + 26) + le16(local + 28);
    if (entry.compressedSize > std::numeric_limits<std::size_t>::max() / 2) {
        return false;
    }
    member.name = entry.name;
    member.method = entry.method;
    member.crc = entry.crc;
    member.size = entry.size;
    member.data.resize(static_cast<std::size_t>(entry.compressedSize));
    if (!member.data.empty() && !readAt(data, member.data.data(), member.data.size())) {
        member.data.clear();
        return false;
    }
    return true;
}

bool BlobArchive::read(std::size_t index, std::string& bytes)
{
    bytes.clear();
    BlobRawMember member;
    return readRaw(index, member) && decodeMember(member, bytes);
}

// ---------------------------------------------------------------------------
// FileBlob
// ---------------------------------------------------------------------------

FileBlob::~FileBlob()
{
    if (_owner) {
        _owner->release(this);
    }
}

const std::string& FileBlob::path() const
{
    if (!_materialized.load(std::memory_order_acquire) && _owner) {
        _owner->materialize(*this);
    }
    if (inPlace() && _owner && !holds()) {
        _owner->changedOutside();
    }
    return _path;
}

namespace
{
/// The stamp a look at a file is remembered by: none for one written to just
/// now. A second write as soon after may leave it the same time, whose steps are
/// some 15 ms on Windows and two seconds on some disks
DiskStamp settled(const DiskStamp& stamp)
{
    using namespace std::chrono;
    const auto now = duration_cast<nanoseconds>(system_clock::now().time_since_epoch()).count();
    return stamp.mtime < now - 2000000000LL ? stamp : DiskStamp();
}
}  // namespace

namespace
{
enum class FileLook
{
    Read,
    Gone,
    Refused
};

/** Whether the file of a document's folder, <folder>/blobs/<name>, is not there.
 * Told by the system, with the folder itself still there: on a drive that dropped
 * no file is, and none was taken away.
 */
bool isGone(const std::string& path)
{
    namespace fs = std::filesystem;
    const fs::path file(std::u8string(path.begin(), path.end()));
    std::error_code ec;
    if (fs::status(file, ec).type() != fs::file_type::not_found) {
        return false;
    }
    return fs::exists(file.parent_path().parent_path() / "Document.xml", ec);
}

/** Waits a moment for a file another program has (docs/WorkerProcess.md sec 47):
 * false once it was waited long enough. The time is one for all files, not one
 * each: a folder has thousands.
 */
class HoldWait
{
public:
    bool again()
    {
#ifdef _WIN32
        using namespace std::chrono;
        static std::mutex mutex;
        static steady_clock::time_point since;
        static double spent = 0;
        {
            std::lock_guard<std::mutex> guard(mutex);
            const auto now = steady_clock::now();
            if (now - since > seconds(10)) {
                since = now;
                spent = 0;
            }
            if (spent + _next > std::min(2.0, Base::FileInfo::retryStats().budget)) {
                return false;
            }
            spent += _next;
        }
        std::this_thread::sleep_for(duration<double>(_next));
        _next = std::min(_next * 2, 0.1);
        return true;
#else
        // No program keeps another from reading there; what refuses it lasts
        return false;
#endif
    }

private:
    double _next = 0.002;
};

/// The content of a file that others may have open, by its hash
FileLook lookAtFile(const std::string& path, std::string& hash)
{
    HoldWait wait;
    while (true) {
        hash = FileBlobManager::hashFile(path.c_str());
        if (!hash.empty()) {
            return FileLook::Read;
        }
        if (isGone(path)) {
            return FileLook::Gone;
        }
        if (!wait.again()) {
            return FileLook::Refused;
        }
    }
}
}  // namespace

bool FileBlob::holds() const
{
    if (!inPlace()) {
        return true;
    }
    if (_untold.load(std::memory_order_acquire) && _owner) {
        _owner->readUntold();
    }
    if (_untold.load(std::memory_order_acquire)) {
        std::lock_guard<std::mutex> guard(_look);
        _refused = true;
        return true;
    }
    if (_nowhere.load(std::memory_order_acquire)) {
        return false;
    }
    std::lock_guard<std::mutex> guard(_look);
    _refused = false;
    const DiskStamp now = DiskStamp::of(_path);
    if (now.valid() && _seen.valid() && now.sameAs(_seen)) {
        return _held || !inPlace();
    }
    // Remembered below where it was read, and not else
    _seen = DiskStamp();
    std::string hash;
    switch (lookAtFile(_path, hash)) {
        case FileLook::Read:
            _held = hash == _hash;
            if (now.valid()) {
                _seen = settled(now);
            }
            return _held || !inPlace();
        case FileLook::Gone:
            // or copied in meanwhile (FileBlobManager::copyIn())
            return !inPlace();
        case FileLook::Refused:
            break;
    }
    _refused = inPlace();
    return true;
}

bool FileBlob::isRefused() const
{
    if (!holds()) {
        return false;
    }
    std::lock_guard<std::mutex> guard(_look);
    return _refused;
}

bool FileBlob::inArchive() const
{
    return !_materialized.load(std::memory_order_acquire);
}

bool FileBlob::inPack() const
{
    return _packed;
}

bool FileBlob::inPlace() const
{
    return _inPlace.load(std::memory_order_acquire);
}

bool FileBlob::hasExtension(const char* ext) const
{
    return Base::FileInfo("blob." + extension()).hasExtension(ext);
}

std::string FileBlob::extension() const
{
    // The record, set when the blob was made; a blob repathed to a file of
    // another name keeps the type it was made with. The path's own answer
    // for one made before the record was kept (entry 206).
    if (!_ext.empty() || inArchive()) {
        return _ext;
    }
    return FileBlobManager::storedExtension(_path);
}

namespace
{
std::mutex& sourceReaderMutex()
{
    static std::mutex mutex;
    return mutex;
}

std::map<std::string, FileBlobManager::SourceReader>& sourceReaders()
{
    static std::map<std::string, FileBlobManager::SourceReader> readers;
    return readers;
}
}  // namespace

void FileBlobManager::registerSourceReader(const char* ext, SourceReader reader)
{
    std::lock_guard<std::mutex> guard(sourceReaderMutex());
    sourceReaders()[ext ? ext : ""] = reader;
}

std::vector<std::string> FileBlob::sources() const
{
    FileBlobManager::SourceReader reader = nullptr;
    {
        std::lock_guard<std::mutex> guard(sourceReaderMutex());
        auto it = sourceReaders().find(extension());
        if (it != sourceReaders().end()) {
            reader = it->second;
        }
    }
    std::string bytes;
    if (!reader || !read(bytes)) {
        return {};
    }
    return reader(bytes);
}

bool FileBlob::read(std::string& bytes) const
{
    bytes.clear();
    if (inArchive()) {
        return _owner && _owner->readPacked(*this, bytes);
    }
    if (_untold.load(std::memory_order_acquire)) {
        holds();
        if (_untold.load(std::memory_order_acquire)) {
            return false;
        }
    }
    const bool shared = inPlace();
    DiskStamp before;
    HoldWait wait;
    while (true) {
        before = shared ? DiskStamp::of(_path) : DiskStamp();
        Base::ifstream from(Base::FileInfo(_path), std::ios::in | std::ios::binary);
        if (from) {
            bytes.clear();
            bytes.reserve(static_cast<std::size_t>(_size));
            std::vector<char> chunk(64u * 1024u);
            while (from.read(chunk.data(), static_cast<std::streamsize>(chunk.size()))
                   || from.gcount() > 0) {
                bytes.append(chunk.data(), static_cast<std::size_t>(from.gcount()));
            }
            // Half a file is none: refused on the way, not another content
            if (!shared
                || (!from.bad()
                    && (bytes.size() == static_cast<std::size_t>(before.size)
                        || !DiskStamp::of(_path).sameAs(before)))) {
                break;
            }
        }
        else if (!shared) {
            return false;
        }
        if (isGone(_path) || !wait.again()) {
            bytes.clear();
            if (_owner) {
                _owner->changedOutside();
            }
            return false;
        }
    }
    // Another program's file, for all that is known: what was read says what it
    // is, which no look before or after does
    if (shared) {
        const bool same = FileBlobManager::hashBytes(bytes) == _hash;
        {
            std::lock_guard<std::mutex> guard(_look);
            _held = same;
            // Written to while it was read: looked at again
            _seen = DiskStamp::of(_path).sameAs(before) ? settled(before) : DiskStamp();
        }
        if (!same) {
            bytes.clear();
            if (_owner) {
                _owner->changedOutside();
            }
            return false;
        }
    }
    return true;
}

// ---------------------------------------------------------------------------
// FileBlobManager
// ---------------------------------------------------------------------------

FileBlobManager::FileBlobManager(FileHistory* history)
    : _history(history)
{}

FileBlobManager::~FileBlobManager()
{
    stopWorker();
    // Blobs can outlive the manager -- an undo snapshot or the clipboard may
    // still hold one -- and the save set holds strong references of its own.
    // Detach them all first so ~FileBlob does not call release() on a manager
    // whose members are already being destroyed. Nothing leaks: the document's
    // transient directory is removed wholesale when it closes.
    std::lock_guard<std::mutex> guard(_mutex);
    for (auto& entry : _blobs) {
        if (auto blob = entry.second.lock()) {
            blob->_owner = nullptr;
        }
    }
    for (auto& entry : _saveSet) {
        if (entry.second) {
            entry.second->_owner = nullptr;
        }
    }
    for (auto& entry : _restoreHold) {
        if (entry.second) {
            entry.second->_owner = nullptr;
        }
    }
    _restoreHold.clear();
    _saveSet.clear();
    _blobs.clear();
    _unflushed.clear();
    // The segment files go with their last reader; the transient directory
    // they are in goes with the document.
    _segments.clear();
}

FileBlobManager& FileBlobManager::defaultManager()
{
    static FileBlobManager manager(nullptr);
    return manager;
}

FileBlobManager& FileBlobManager::managerFor(const PropertyContainer* container)
{
    if (container) {
        if (auto doc = container->getOwnerDocument()) {
            return doc->getFileBlobManager();
        }
    }
    auto recorder = BlobRecorder::current();
    if (recorder && recorder->store()) {
        return *recorder->store();
    }
    return defaultManager();
}

std::string FileBlobManager::transientPath() const
{
    if (!_history) {
        return Base::FileInfo::getTempPath();
    }
    return QDir::fromNativeSeparators(QString::fromUtf8(_history->directory().c_str()))
        .toUtf8()
        .constData();
}

void FileBlobManager::repath(const FileBlobHandle& blob, const std::string& path)
{
    if (!blob) {
        return;
    }
    std::lock_guard<std::mutex> guard(_mutex);
    blob->_path = path;
    blob->found();
}

std::string FileBlobManager::relocatedPath(const FileBlobHandle& blob) const
{
    // Content still in the archive copy has no file to have moved, and asking
    // for its path would write one.
    if (!blob || blob->inArchive()) {
        return {};
    }
    // The transient directory is renamed with its contents, so the file is
    // still called what it was called; only the directory leading to it has
    // moved. Reading the name back off the stale path is what keeps this
    // independent of how the store names its files.
    return blobDir() + "/" + Base::FileInfo(blob->path()).fileName();
}

void FileBlobManager::relocate()
{
    // The archive copies moved with the directory as well, and like the files
    // they keep their names: only the directory leading to them is stale.
    for (const auto& archive : liveArchives()) {
        const std::string current = archive->path();
        if (Base::FileInfo(current).exists()) {
            continue;
        }
        Base::FileInfo moved(blobDir() + "/" + Base::FileInfo(current).fileName());
        if (moved.exists()) {
            archive->setPath(moved.filePath());
        }
    }
    for (const auto& blob : blobs()) {
        // A file of the document's folder did not move with the directory.
        if (blob->inArchive() || blob->inPlace()) {
            continue;
        }
        if (Base::FileInfo(blob->path()).exists()) {
            continue;
        }
        Base::FileInfo moved(relocatedPath(blob));
        if (moved.exists()) {
            repath(blob, moved.filePath());
        }
    }
}

std::vector<std::shared_ptr<BlobArchive>> FileBlobManager::liveArchives() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    std::vector<std::shared_ptr<BlobArchive>> live;
    for (const auto& archive : _archives) {
        if (auto held = archive.lock()) {
            live.push_back(std::move(held));
        }
    }
    return live;
}

void FileBlobManager::closeArchives()
{
    for (const auto& archive : liveArchives()) {
        archive->close();
    }
}

namespace
{
uint64_t fileSize(const char* path)
{
    return Base::FileInfo(path).size();
}

/** Is \a name the name `stem` + `ext` would produce, suffix and all?
 *
 * A derived name carries a `-N` before its extension only to break a
 * collision. Telling a numbered variant of a name from a different name is
 * what lets the index pin a suffix: the name is still this referrer's, so it
 * is kept rather than reassigned by scan order.
 */
bool sameBaseName(const std::string& name, const std::string& stem, const std::string& ext)
{
    if (name.size() < stem.size() + ext.size()) {
        return false;
    }
    if (name.compare(0, stem.size(), stem) != 0) {
        return false;
    }
    if (name.compare(name.size() - ext.size(), ext.size(), ext) != 0) {
        return false;
    }
    const std::string middle = name.substr(stem.size(), name.size() - stem.size() - ext.size());
    if (middle.empty()) {
        return true;
    }
    if (middle.size() < 2 || middle[0] != '-') {
        return false;
    }
    return std::all_of(middle.begin() + 1, middle.end(), [](unsigned char chr) {
        return std::isdigit(chr) != 0;
    });
}

std::string numberedName(const std::string& stem, const std::string& ext, int number)
{
    return stem + "-" + std::to_string(number) + ext;
}

/** Is this safe to append to a derived name?
 *
 * The extension comes from the name a property was given, which comes from
 * Python and is not a file name the store chose -- so it is taken only when it
 * cannot turn a name into a path. Nothing is lost by dropping a strange one:
 * the extension is a courtesy to whatever opens the file, and identity is the
 * hash either way.
 */
bool isPlainExtension(const std::string& ext)
{
    return !ext.empty() && ext.size() <= 16
        && std::all_of(ext.begin(), ext.end(), [](unsigned char chr) {
               return std::isalnum(chr) != 0 || chr == '_' || chr == '-';
           });
}

/// Names a save wrote before the content index existed, which are the SHA-1
/// of what they hold and so identifiable as nothing else in the directory is.
bool isContentAddressedName(const std::string& name)
{
    return name.size() == 40
        && std::all_of(name.begin(), name.end(), [](unsigned char chr) {
               return std::isxdigit(chr) != 0;
           });
}

}  // namespace

std::string FileBlobManager::hashFile(const char* path)
{
    QFile file(QString::fromUtf8(path));
    if (!file.open(QIODevice::ReadOnly)) {
        return {};
    }

    QCryptographicHash hash(QCryptographicHash::Sha1);
    if (!hash.addData(&file)) {
        return {};
    }
    return hash.result().toHex().constData();
}

std::string FileBlobManager::hashBytes(const std::string& bytes)
{
    QCryptographicHash hash(QCryptographicHash::Sha1);
    hash.addData(QByteArrayView(bytes.data(), static_cast<qsizetype>(bytes.size())));
    return hash.result().toHex().constData();
}

const char* FileBlobManager::archivePrefix()
{
    return "blobs/";
}

const char* FileBlobManager::indexName()
{
    return "Content.xml";
}

BlobReferrer FileBlobManager::referrerOf(const Property* prop, const DocumentObject* object)
{
    BlobReferrer referrer;
    if (!prop) {
        return referrer;
    }

    // Asked of the interface, not of one concrete class: a property that
    // stores a file knows what it holds, and a list of concrete types here is
    // a list of what gets a useful name -- everything left off it silently
    // gets none. PropertyFileIncluded answers with the extension of the name
    // the user gave the file, so the derived name says what the file is
    // without inheriting a name that can change under it.
    if (auto referrerProp = dynamic_cast<const BlobReferrerProperty*>(prop)) {
        const std::string ext = referrerProp->blobExtension();
        if (isPlainExtension(ext)) {
            referrer.ext = "." + ext;
        }
    }

    if (!object) {
        object = Base::freecad_dynamic_cast<DocumentObject>(prop->getContainer());
    }
    if (!object || !object->isAttachedToDocument()) {
        // No object anchors a name -- a document-level property, or a view's
        // own property. Both still have one: the property names itself, and
        // getPersistentName() is what the container is called in its own
        // document across a save and a reload. That is not getFullName():
        // a view's carries an id from a process-wide counter, and the same
        // document saved id 5 in one session and 4 in the next, so a name
        // built from it would move the file on every save. A view's
        // persistent name is stored in the document and given back to it,
        // so View1.Render_PBREnvImageData stays that view's file however
        // many views the document has.
        if (prop->hasName()) {
            const std::string container =
                prop->getContainer() ? prop->getContainer()->getPersistentName()
                                     : std::string();
            referrer.name = container.empty()
                ? prop->getName()
                : container + "." + prop->getName();
        }
        return referrer;
    }

    referrer.id = object->getID();
    // getFileName() is Object.Property for an object's property and
    // Object.ViewObject.Property for a view provider's, so the marker that
    // keeps the two tiers from colliding on one name comes for free.
    referrer.name = prop->getFileName();
    return referrer;
}

void FileBlobManager::beginSave(Base::Writer& writer)
{
    // Declared before the lock, so it dies after the lock is released.
    // Dropping the last reference to a blob runs ~FileBlob, which calls
    // release() and takes this same mutex -- and the save set really can hold
    // the last reference, to content a property has since replaced. Doing
    // that under the lock deadlocks the thread against itself.
    std::unordered_map<std::string, FileBlobHandle> expiring;
    // Process-wide, so no two saves anywhere share a number -- see
    // saveGeneration().
    static std::atomic<uint64_t> saves {0};
    std::lock_guard<std::mutex> guard(_mutex);
    _generation = ++saves;
    expiring.swap(_saveSet);
    // Referrers are recomputed from scratch every save. Nothing is carried
    // forward, so a deleted object cannot leave a name behind it.
    _saveRefs.clear();
    _saveUnread.clear();
    _saveExts.clear();
    _leftOut.clear();
    _keepAll = false;
    // Decided once, before a single referrer has been written. Below schema 5
    // the properties still carry their own copies; above ForceXML level 3 the
    // caller wants a document that carries its content inside the XML, which
    // is a different place to put the same table, not a reason to give up
    // sharing it.
    if (writer.getSchemaVersion() < 5) {
        _format = BlobFormat::None;
    }
    else if (writer.isForceXML() > 3) {
        _format = BlobFormat::InlineXml;
    }
    else {
        _format = BlobFormat::Entries;
    }
}

uint64_t FileBlobManager::saveGeneration() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _generation;
}

FileBlobManager::BlobFormat FileBlobManager::blobFormat() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _format;
}

bool FileBlobManager::hasInlineBlobs() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _format == BlobFormat::InlineXml && !_saveSet.empty();
}

namespace
{
thread_local BlobRecorder* currentRecorder = nullptr;
}

BlobRecorder::BlobRecorder(FileBlobManager* store)
    : _previous(currentRecorder)
    , _store(store)
{
    currentRecorder = this;
}

BlobRecorder::~BlobRecorder()
{
    currentRecorder = _previous;
}

BlobRecorder* BlobRecorder::current()
{
    return currentRecorder;
}

void BlobRecorder::add(const FileBlobHandle& blob)
{
    if (std::none_of(_blobs.begin(), _blobs.end(),
                     [&blob](const FileBlobHandle& held) { return held == blob; })) {
        _blobs.push_back(blob);
    }
}

void FileBlobManager::noteReferenced(const FileBlobHandle& blob, const BlobReferrer& referrer)
{
    if (!blob) {
        return;
    }
    // A capture, not a save: record what the value names and leave the
    // save set to the save it belongs to.
    if (auto recorder = BlobRecorder::current()) {
        recorder->add(blob);
        return;
    }
    // Replaced entry released after the lock, see beginSave().
    FileBlobHandle expiring;
    std::lock_guard<std::mutex> guard(_mutex);
    if (_leftOut.count(blob->hash())) {
        return;
    }
    auto& slot = _saveSet[blob->hash()];
    expiring = std::move(slot);
    slot = blob;

    // What the content is, kept apart from who refers to it: a referrer
    // that cannot name the file can still say what kind of file it is,
    // and a blob named by its hash has nowhere else to get that from.
    if (!referrer.ext.empty()) {
        auto& ext = _saveExts[blob->hash()];
        if (ext.empty()) {
            ext = referrer.ext;
        }
    }

    if (referrer.name.empty()) {
        // A caller that cannot say who is referring -- a property writing
        // itself out through a path the collect pass does not walk -- still
        // keeps the content in the save set. It just does not get to name it.
        return;
    }
    auto& referrers = _saveRefs[blob->hash()];
    // Shared content is one file with several referrers, and the same
    // property can be noted twice: once by the collect pass and once by its
    // own Save().
    if (std::none_of(referrers.begin(), referrers.end(), [&referrer](const BlobReferrer& other) {
            return other.id == referrer.id && other.name == referrer.name;
        })) {
        referrers.push_back(referrer);
    }
}

void FileBlobManager::dropReferenced(const FileBlobHandle& blob)
{
    if (!blob) {
        return;
    }
    // Released after the lock, as in beginSave(): this may hold the last
    // reference, and ~FileBlob takes the same mutex.
    FileBlobHandle expiring;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        auto it = _saveSet.find(blob->hash());
        if (it == _saveSet.end() || it->second != blob) {
            return;
        }
        expiring = std::move(it->second);
        _saveSet.erase(it);
        _saveRefs.erase(blob->hash());
    }
}

std::vector<FileBlobHandle> FileBlobManager::collected() const
{
    std::vector<FileBlobHandle> pending;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        pending.reserve(_saveSet.size());
        for (const auto& entry : _saveSet) {
            pending.push_back(entry.second);
        }
    }
    // Hash order, so the same document always produces the same file.
    std::sort(pending.begin(), pending.end(),
              [](const FileBlobHandle& a, const FileBlobHandle& b) {
                  return a->hash() < b->hash();
              });
    return pending;
}

std::vector<std::pair<std::string, FileBlobHandle>> FileBlobManager::collectedEntries() const
{
    std::vector<std::pair<std::string, FileBlobHandle>> out;
    for (auto& entry : planSave({})) {
        out.emplace_back(std::move(entry.name), std::move(entry.blob));
    }
    return out;
}

std::vector<std::pair<std::string, FileBlobHandle>> FileBlobManager::versionEntries() const
{
    const std::string& history = historyReferrer();
    std::vector<std::pair<std::string, FileBlobHandle>> out;
    for (auto& entry : planSave({})) {
        const bool onlyHistory = !entry.referrers.empty()
            && std::all_of(entry.referrers.begin(), entry.referrers.end(),
                           [&history](const std::string& r) { return r == history; });
        if (!onlyHistory)
            out.emplace_back(std::move(entry.name), std::move(entry.blob));
    }
    return out;
}

std::vector<std::pair<std::string, FileBlobHandle>> FileBlobManager::restoredEntries() const
{
    std::vector<FileBlobHandle> live = blobs();
    std::sort(live.begin(), live.end(), [](const FileBlobHandle& a, const FileBlobHandle& b) {
        return a->hash() < b->hash();
    });
    std::unordered_map<std::string, std::string> names;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        names = _restoreNames;
    }
    std::vector<std::pair<std::string, FileBlobHandle>> out;
    std::set<std::string> taken;
    for (auto& blob : live) {
        auto it = names.find(blob->hash());
        std::string name;
        if (it != names.end() && taken.insert(it->second).second) {
            name = it->second;
        }
        else {
            // Content no entry named, or one sharing a name with other
            // content (two copies of an archive disagreeing): the hash.
            const std::string ext = blob->extension();
            name = blob->hash() + (ext.empty() ? "" : "." + ext);
            taken.insert(name);
        }
        out.emplace_back(std::move(name), std::move(blob));
    }
    return out;
}

void FileBlobManager::nameRestored(const FileBlobHandle& blob, const std::string& name)
{
    if (!blob) {
        return;
    }
    const std::string prefix = archivePrefix();
    std::lock_guard<std::mutex> guard(_mutex);
    _restoreNames[blob->hash()] =
        name.compare(0, prefix.size(), prefix) == 0 ? name.substr(prefix.size()) : name;
}

std::vector<FileBlobManager::SaveEntry>
FileBlobManager::planSave(const std::map<std::string, BlobIndexEntry>& previous,
                          const std::set<std::string>& avoid) const
{
    const std::vector<FileBlobHandle> pending = collected();

    std::unordered_map<std::string, std::vector<BlobReferrer>> refs;
    std::unordered_map<std::string, std::string> knownExts;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        refs = _saveRefs;
        knownExts = _saveExts;
    }

    std::vector<SaveEntry> entries;
    std::vector<std::string> stems;
    std::vector<std::string> exts;
    entries.reserve(pending.size());
    stems.reserve(pending.size());
    exts.reserve(pending.size());

    for (const auto& blob : pending) {
        std::vector<BlobReferrer> mine;
        auto found = refs.find(blob->hash());
        if (found != refs.end()) {
            mine = found->second;
        }
        // An object behind the referrer wins the name: an unanchored one
        // carries id 0 and would otherwise sort first and take the name of
        // content it merely shares -- Box.Shape is the better name for a
        // shape a view property happens to hold a copy of.
        std::sort(mine.begin(), mine.end(), [](const BlobReferrer& a, const BlobReferrer& b) {
            return std::make_tuple(a.id == 0, a.id, a.name)
                 < std::make_tuple(b.id == 0, b.id, b.name);
        });

        SaveEntry entry;
        entry.blob = blob;
        for (const auto& referrer : mine) {
            entry.referrers.push_back(std::to_string(referrer.id) + ":" + referrer.name);
        }

        // The name belongs to the *naming referrer* -- the live referrer with
        // the lowest object id -- and not to the referrer set. A rule that
        // kept a name while any referrer survived would let a blob shared by
        // Box and Cyl keep the name Box.Image.png after Box was deleted, and
        // internal names are reused, so a newly created Box would find its
        // rightful name squatted on. Re-deriving means the two generations
        // can never be live in the same save.
        std::string stem;
        std::string ext;
        if (!mine.empty()) {
            stem = mine.front().name;
            ext = mine.front().ext;
        }
        if (stem.empty()) {
            // Nothing can name it -- a view's own property, or a caller that
            // did not say who was referring. Content addressing is then all
            // there is, and a hash at least does not move while the content
            // does not. The extension stays: a name says nothing about the
            // content, but the file still has to be openable by whoever
            // reads it back, and a stored environment image that arrived
            // as a bare hash was taken for something Qt could read.
            stem = blob->hash();
            auto known = knownExts.find(blob->hash());
            ext = known != knownExts.end() ? known->second : std::string();
        }
        // *** The stem is Object.Property, and both halves are named by
        // whoever made them: an object's name only has to be a Python
        // identifier, which admits any length and every script name Windows
        // reads as a device, and a property's name admits the same. A
        // directory project writes this as a real file, so a name the file
        // system refuses loses the geometry with nothing but a line in the
        // report view (docs/SharedShapeStorage.md sec 12.1). A name that was
        // already fine is unchanged, so no existing project's files move.
        stem = Base::Tools::portableFileName(stem, 120 - ext.size());
        stems.push_back(std::move(stem));
        exts.push_back(std::move(ext));
        entries.push_back(std::move(entry));
    }

    // Assign in referrer order rather than in the content order collected()
    // hands back: which name a collision resolves to must not depend on some
    // other file's bytes having changed.
    std::vector<std::size_t> order(entries.size());
    std::iota(order.begin(), order.end(), 0);
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        return std::tie(stems[a], exts[a], entries[a].blob->hash())
            < std::tie(stems[b], exts[b], entries[b].blob->hash());
    });

    std::set<std::string> taken;
    // A name the previous index gave to this exact content is kept as it
    // stands, suffix included. That is what pins a collision suffix: without
    // it the numbering follows scan order and can migrate between saves,
    // which is the one way a stable name still produces a spurious diff.
    for (std::size_t i : order) {
        for (const auto& prev : previous) {
            if (prev.second.hash != entries[i].blob->hash()) {
                continue;
            }
            if (!sameBaseName(prev.first, stems[i], exts[i])) {
                continue;
            }
            if (!taken.insert(prev.first).second) {
                continue;
            }
            entries[i].name = prev.first;
            break;
        }
    }
    for (std::size_t i : order) {
        if (!entries[i].name.empty()) {
            continue;
        }
        // A name in `avoid` holds other content that someone may be reading
        // where it is (sec 38.9): derived content goes elsewhere.
        std::string candidate = stems[i] + exts[i];
        for (int number = 1; avoid.count(candidate) || !taken.insert(candidate).second;
             ++number) {
            candidate = numberedName(stems[i], exts[i], number);
        }
        entries[i].name = std::move(candidate);
    }

    std::sort(entries.begin(), entries.end(), [](const SaveEntry& a, const SaveEntry& b) {
        return a.name < b.name;
    });
    return entries;
}

std::map<std::string, BlobIndexEntry> FileBlobManager::readIndex(const std::string& path,
                                                                 bool* refused)
{
    if (refused) {
        *refused = false;
    }
    Base::FileInfo fi(path);
    HoldWait wait;
    while (fi.exists()) {
        Base::ifstream from(fi, std::ios::in | std::ios::binary);
        const std::string all {std::istreambuf_iterator<char>(from),
                               std::istreambuf_iterator<char>()};
        // A part of it is none
        if (from.is_open() && !from.bad() && all.size() == static_cast<std::size_t>(fi.size())) {
            std::istringstream text(all);
            return readIndex(text, path);
        }
        // Another program has it, for a moment as a rule
        if (!wait.again()) {
            if (refused) {
                *refused = true;
            }
            break;
        }
    }
    return {};
}

std::map<std::string, BlobIndexEntry> FileBlobManager::readIndex(std::istream& from,
                                                                 const std::string& path)
{
    std::map<std::string, BlobIndexEntry> index;
    try {
        Base::XMLReader reader(path.c_str(), from);
        if (!reader.isValid()) {
            return index;
        }
        // No element count: two branches that each add a file must merge
        // textually, and a count is exactly the line they would both edit.
        while (reader.readNextElement()) {
            if (std::strcmp(reader.localName(), "F") != 0) {
                continue;
            }
            if (!reader.hasAttribute("n") || !reader.hasAttribute("h")) {
                continue;
            }
            BlobIndexEntry entry;
            entry.hash = reader.getAttribute("h");
            if (reader.hasAttribute("r")) {
                std::istringstream tokens(reader.getAttribute("r"));
                std::string token;
                while (tokens >> token) {
                    entry.referrers.push_back(token);
                }
            }
            // A file of this folder, "Box.Shape.brp": any other name is not
            // one a save chose, and would be written or taken away as one
            const std::string name = reader.getAttribute("n");
            if (name.find_first_of("/\\") != std::string::npos || !Base::isInnerName(name)) {
                FC_WARN("Not a file of this folder: '" << name << "' in " << path);
                continue;
            }
            index[name] = std::move(entry);
        }
    }
    catch (const Base::Exception& e) {
        // An unreadable index is not an error: it only means a save cannot
        // keep the names the last one chose, and has to derive them again.
        FC_WARN("Failed to read " << path << ": " << e.what());
        index.clear();
    }
    return index;
}

void FileBlobManager::writeIndex(Base::Writer& writer, const std::vector<SaveEntry>& entries,
                                 const std::map<std::string, BlobIndexEntry>& carried)
{
    writer.putNextEntry((std::string(archivePrefix()) + indexName()).c_str());
    std::ostream& str = writer.Stream();
    str << "<?xml version='1.0' encoding='utf-8'?>\n"
        << "<FileStore v=\"1\">\n";
    // One element per line and sorted by name, so a content edit is a one-line
    // diff and two branches touching different parts of a project merge.
    // `entries` are sorted by name already; `carried` (a map) too.
    auto next = carried.begin();
    for (const auto& entry : entries) {
        for (; next != carried.end() && next->first < entry.name; ++next) {
            writeIndexLine(str, next->first, next->second.hash, next->second.referrers);
        }
        writeIndexLine(str, entry.name, entry.blob->hash(), entry.referrers);
    }
    for (; next != carried.end(); ++next) {
        writeIndexLine(str, next->first, next->second.hash, next->second.referrers);
    }
    str << "</FileStore>\n";
}

void FileBlobManager::writeIndexLine(std::ostream& str, const std::string& name,
                                     const std::string& hash,
                                     const std::vector<std::string>& referrers)
{
    str << "  <F n=\"" << Base::Persistence::encodeAttribute(name) << "\" h=\"" << hash
        << "\" r=\"";
    for (std::size_t i = 0; i < referrers.size(); ++i) {
        str << (i ? " " : "") << referrers[i];
    }
    str << "\"/>\n";
}

std::string FileBlobManager::indexText(const std::map<std::string, BlobIndexEntry>& entries)
{
    std::ostringstream str;
    str << "<?xml version='1.0' encoding='utf-8'?>\n"
        << "<FileStore v=\"1\">\n";
    for (const auto& entry : entries) {
        writeIndexLine(str, entry.first, entry.second.hash, entry.second.referrers);
    }
    str << "</FileStore>\n";
    return str.str();
}

void FileBlobManager::noteLost(const std::string& hash)
{
    std::lock_guard<std::mutex> guard(_mutex);
    _lostHashes.insert(hash);
}

bool FileBlobManager::stays(const std::string& name, const std::string& hash) const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _staying.count(name) || _lostHashes.count(hash);
}

const std::string& FileBlobManager::historyReferrer()
{
    // The History property is the document's, so its referrer is id 0 and
    // named after the property (referrerOf()).
    static const std::string history = "0:History";
    return history;
}

std::vector<std::string> FileBlobManager::pruned(const std::string& dir,
                                                const std::map<std::string, BlobIndexEntry>& previous,
                                                const std::set<std::string>& kept, bool alone)
{
    std::vector<std::string> out;
    // Another process has the folder open and may read any of these where
    // it is (sec 38.9): they stay, and a save made alone takes them.
    if (!alone) {
        return out;
    }
    for (const auto& entry : previous) {
        if (kept.count(entry.first) || stays(entry.first, entry.second.hash)) {
            continue;
        }
        for (const auto& name : {entry.first, Base::StoredEntry::folderName(entry.first)}) {
            if (Base::FileInfo(dir + name).exists()) {
                // Not what the index says: another program wrote it, and it is
                // somebody's work (sec 38.24)
                std::string is;
                if (name == entry.first
                    && lookAtFile(FileHistory::canonicalPath(dir) + "/" + name, is)
                        != FileLook::Read) {
                    FC_LOG("left in the folder, as it cannot be read now: " << name);
                    continue;
                }
                if (name == entry.first && is != entry.second.hash) {
                    const std::string path = FileHistory::canonicalPath(dir) + "/" + name;
                    const std::string text = "'" + (archivePrefix() + name)
                        + "' was changed by another program, and is no file of the document any "
                          "more: it is left in the folder";
                    if (!wasSaid(path) && sayOnce("left " + path)) {
                        FC_WARN(text);
                    }
                    else {
                        FC_LOG(text);
                    }
                    continue;
                }
                out.push_back(name);
            }
        }
    }

    // Files a save wrote before the index existed are named by their content
    // hash. They are ours by construction, and nothing else can identify them
    // once the names have moved -- so they are the one thing outside the
    // previous index that is removed. Without this an upgraded project keeps
    // every orphan it ever accumulated, and `git add -A` commits them all.
    // What a user put there stays.
    QDir source(QString::fromUtf8(dir.c_str()));
    if (!source.exists()) {
        return out;
    }
    for (const QFileInfo& info : source.entryInfoList(QDir::Files)) {
        const std::string name = info.fileName().toUtf8().constData();
        if (kept.count(name) || previous.count(name) || !isContentAddressedName(name)) {
            continue;
        }
        out.push_back(name);
    }
    return out;
}

void FileBlobManager::writeBlobs(Base::Writer& writer)
{
    // Entries are one of the two places the content can go; writeInlineBlobs()
    // has already written it if the answer was the other one. Below schema 5
    // there is no table at all and the properties carry their own copies.
    if (blobFormat() != BlobFormat::Entries) {
        return;
    }

    // Saving under a new name gives the document a new transient directory,
    // which leaves every stored path stale. Repaired here rather than in the
    // property, because the properties of the view tier are written after this
    // point and would be repaired too late.
    relocate();

    // No repack or merge while a save reads the segments (sec 15.8).
    struct Saving
    {
        std::atomic<int>& count;
        explicit Saving(std::atomic<int>& count)
            : count(count)
        {
            ++count;
        }
        ~Saving()
        {
            --count;
        }
    } saving(_saving);

    auto* fileWriter = dynamic_cast<Base::FileWriter*>(&writer);
    std::string dir;
    std::map<std::string, BlobIndexEntry> previous;
    // Another process has the folder open and may read its blobs where they
    // are (sec 38.9): no name it found is given other content, and none is
    // taken away.
    bool alone = true;
    std::set<std::string> avoid;
    // Those that are links out of the folder, which were not read
    // (restoreFromDirectory()): they stay, and so do their names
    std::map<std::string, BlobIndexEntry> carried;
    if (fileWriter) {
        dir = fileWriter->getDirName() + "/" + archivePrefix();
        // Read the index out of the directory being written, rather than
        // remembering the one this document last wrote: a save-as writes
        // somewhere else, where what is on disk is the only thing that says
        // what the names there mean. An archive has no previous state to
        // read, and rewrites every entry.
        bool refused = false;
        previous = readIndex(dir + indexName(), &refused);
        if (refused) {
            // What the folder has cannot be told from what it has not
            THROWM(Base::FileSystemError,
                   sentence(QT_TRANSLATE_NOOP(
                                "App", "Not saved: '%1' cannot be read now: another program may "
                                "have it open, or the folder is not to be reached. Try again once "
                                "it can be read"),
                            {std::string(archivePrefix()) + indexName()}))
        }
        // Nor is any where a value could not be read (keepAll())
        alone = FileOpeners::others(fileWriter->getDirName()).empty() && !_keepAll;
        Base::InnerFolder folder(fileWriter->getDirName());
        for (auto it = previous.begin(); it != previous.end();) {
            if (Base::FileInfo(dir + it->first).exists()
                && !folder.has(archivePrefix() + it->first)) {
                // Not where a file of this content is, should there be one now
                avoid.insert(it->first);
                carried.insert(*it);
                it = previous.erase(it);
            }
            else {
                ++it;
            }
        }
        {
            // One that stays, and is in no index to say what it is
            std::lock_guard<std::mutex> guard(_mutex);
            for (const auto& name : _staying) {
                if (!previous.count(name) && Base::FileInfo(dir + name).exists()) {
                    avoid.insert(name);
                }
            }
        }
        if (!alone) {
            for (const auto& entry : previous) {
                avoid.insert(entry.first);
            }
            QDir source(QString::fromUtf8(dir.c_str()));
            for (const QFileInfo& info : source.entryInfoList(QDir::Files)) {
                avoid.insert(info.fileName().toUtf8().constData());
            }
        }
    }

    dropChanged(fileWriter ? FileHistory::canonicalPath(dir) + "/" : std::string());

    // Files that could not be read keep their names, but for one whose content
    // is here after all
    std::map<std::string, Unread> unread;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        for (const auto& file : _saveUnread) {
            if (!_saveSet.count(file.first)) {
                std::string name = file.second.name;
                for (int number = 1; !avoid.insert(name).second; ++number) {
                    name = std::to_string(number) + "." + file.second.name;
                }
                unread[file.first] = file.second;
                unread[file.first].name = name;
            }
        }
    }

    const std::vector<SaveEntry> entries = planSave(previous, avoid);
    if (entries.empty() && previous.empty() && unread.empty()) {
        // Nothing to write and nothing to take back: leave the directory
        // without a blobs/ in it at all.
        return;
    }

    // A directory writer needs the subdirectory to exist before an entry can
    // be opened inside it.
    if (fileWriter) {
        Base::FileInfo(dir).createDirectory();
    }

    // Whether the index says that the file of this name has this content, and
    // no other program was met that changed it (sec 38.24)
    std::set<std::string> changed;
    if (fileWriter) {
        const std::string own = FileHistory::canonicalPath(dir) + "/";
        std::lock_guard<std::mutex> guard(_mutex);
        for (const auto& path : _changedFiles) {
            if (path.compare(0, own.size(), own) == 0) {
                changed.insert(path.substr(own.size()));
            }
        }
    }
    const auto isThere = [&](const SaveEntry& entry) {
        auto found = previous.find(entry.name);
        return found != previous.end() && found->second.hash == entry.blob->hash()
            && (!changed.count(entry.name)
                || hashFile((dir + entry.name).c_str()) == entry.blob->hash());
    };

    // What this process reads where it is and the save is about to replace
    // or take away is copied in first (sec 38.9): a name given other content,
    // and the files pruned below.
    std::set<std::string> kept;
    std::set<std::string> there;
    std::vector<std::string> leaving;
    for (const auto& entry : entries) {
        kept.insert(entry.name);
        // A file there that the index does not say holds this content: one
        // a save left while another process read the folder is not in it.
        if (fileWriter && Base::FileInfo(dir + entry.name).exists()) {
            if (isThere(entry)) {
                there.insert(entry.name);
                continue;
            }
            leaving.push_back(entry.name);
            // Of the index and with other content than that says: another
            // program's, which goes with this save
            auto found = previous.find(entry.name);
            const std::string is = hashFile((dir + entry.name).c_str());
            if (found != previous.end() && is != found->second.hash && is != entry.blob->hash()) {
                FC_WARN("'" << archivePrefix() << entry.name
                            << "' was changed by another program, and is replaced by this save");
            }
        }
    }
    for (const auto& entry : carried) {
        kept.insert(entry.first);
    }
    for (const auto& file : unread) {
        kept.insert(file.second.name);
        kept.insert(Base::StoredEntry::folderName(file.second.name));
        auto& entry = carried[file.second.name];
        entry.hash = file.first;
        entry.referrers = file.second.referrers;
    }
    const std::vector<std::string> dropping =
        fileWriter ? pruned(dir, previous, kept, alone) : std::vector<std::string>();
    if (fileWriter) {
        leaving.insert(leaving.end(), dropping.begin(), dropping.end());
        copyInNames(dir, leaving);
        // Or it would go with this save
        const std::string own = FileHistory::canonicalPath(dir) + "/";
        const std::set<std::string> names(leaving.begin(), leaving.end());
        for (const auto& blob : collected()) {
            if (blob->inPlace() && blob->_path.compare(0, own.size(), own) == 0
                && names.count(blob->_path.substr(own.size())) && blob->isRefused()) {
                THROWM(Base::FileSystemError, notSavedText(*blob))
            }
        }
    }

    // A file left while another process reads the folder stays in the index
    // as it was (sec 38.9), so that the save made alone that prunes it knows
    // it is the store's.
    // So does one this session could not read, or that a value misses: better one
    // file too many than a shape gone (register 1586)
    if (fileWriter) {
        for (const auto& entry : previous) {
            if (!kept.count(entry.first) && (!alone || stays(entry.first, entry.second.hash))
                && Base::FileInfo(dir + entry.first).exists()) {
                carried.insert(entry);
            }
        }
    }

    // The index first, so that what is here can be known without reading the
    // content -- which is what a deferred read by name will need.
    writeIndex(writer, entries, carried);

    // The entries are where a save of a large document spends its bytes -- a
    // building's worth of shapes is thousands of them -- so this is a phase
    // the progress indicator has to see. Ticked before the skip below, so a
    // save that rewrites nothing still walks the bar to the end.
    const std::size_t progressBase = writer.progressBase();
    for (const auto& entry : entries) {
        writer.stepProgress(progressBase, entries.size());
        if (fileWriter) {
            // Names are derived now, so a file existing proves nothing about
            // what is in it. Only the index does: it recorded what this name
            // held when it was last written, and equal hashes over an
            // existing file is the whole proof. That is what keeps repeated
            // saves of a document with a large embedded file cheap.
            if (there.count(entry.name)) {
                continue;
            }
        }
        const std::string entryName = std::string(archivePrefix()) + entry.name;
        if (entry.blob->inPack()) {
            // The member as the pack store holds it, compressed once in its
            // life: an archive takes it raw (sec 15.7), and only a writer
            // that cannot -- a project directory -- is handed it decoded.
            std::shared_ptr<const BlobRawMember> member = readMember(*entry.blob);
            if (!member) {
                std::stringstream str;
                str << "FileBlobManager::writeBlobs(): content " << entry.blob->hash()
                    << " cannot be read back out of the document's blob store.";
                THROWM(Base::FileSystemError, str.str())
            }
            // An archive asked to carry deflate (sec 38.10) gets content taken
            // in as zstd -- before the document asked -- compressed again.
            if (!fileWriter && deflates() && member->method != zipDeflate) {
                std::string bytes;
                if (decodeMember(*member, bytes)) {
                    member = encodeMember(bytes, member->name, true);
                }
            }
            Base::Writer::RawEntry raw;
            raw.method = member->method;
            raw.crc = member->crc;
            raw.size = member->size;
            raw.data = member->data.data();
            raw.compressedSize = member->data.size();
            if (writer.putRawEntry(entryName.c_str(), raw)) {
                continue;
            }
            std::string bytes;
            if (!decodeMember(*member, bytes)) {
                std::stringstream str;
                str << "FileBlobManager::writeBlobs(): content " << entry.blob->hash()
                    << " cannot be decoded.";
                THROWM(Base::FileSystemError, str.str())
            }
            writer.putNextEntry(entryName.c_str());
            writer.Stream().write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
            continue;
        }
        if (entry.blob->inPlace() && !entry.blob->holds()) {
            // Of this folder, under a name the plan did not leave it: an older
            // value's file another program changed
            FC_WARN(changedText(*entry.blob, false) << ": what it was is not in what is saved");
            continue;
        }
        Base::ifstream from(Base::FileInfo(entry.blob->path()), std::ios::in | std::ios::binary);
        for (HoldWait wait; !from && entry.blob->inPlace() && wait.again();) {
            from.clear();
            from.open(Base::FileInfo(entry.blob->path()), std::ios::in | std::ios::binary);
        }
        if (!from && entry.blob->inPlace()) {
            THROWM(Base::FileSystemError, notSavedText(*entry.blob))
        }
        if (!from) {
            std::stringstream str;
            str << "FileBlobManager::writeBlobs(): file '" << entry.blob->path()
                << "' in transient directory doesn't exist.";
            THROWM(Base::FileSystemError, str.str())
        }
        // A file too large for the pack store goes into an archive as its
        // members do, compressed here and taken raw: through the writer's
        // stream it was deflated again at every save, three times slower
        // than zstd, and an embedded history is tens of megabytes (sec
        // 27.69). Past the bound it streams, not to hold it twice.
        constexpr uint64_t rawCap = 256u * 1024u * 1024u;
        if (!fileWriter && entry.blob->size() <= rawCap) {
            std::string bytes(static_cast<std::size_t>(entry.blob->size()), '\0');
            if (from.read(bytes.data(), static_cast<std::streamsize>(bytes.size()))
                && from.peek() == std::char_traits<char>::eof()) {
                auto member = encodeMember(bytes, entry.name, deflates());
                Base::Writer::RawEntry raw;
                raw.method = member->method;
                raw.crc = member->crc;
                raw.size = member->size;
                raw.data = member->data.data();
                raw.compressedSize = member->data.size();
                if (writer.putRawEntry(entryName.c_str(), raw)) {
                    continue;
                }
            }
            from.clear();
            from.seekg(0);
        }
        writer.putNextEntry(entryName.c_str());
        Base::copyWhole(from, writer.Stream(), Base::FileInfo(entryName));
    }

    for (const auto& file : unread) {
        const std::string entryName = std::string(archivePrefix()) + file.second.name;
        // In a folder never as a plain file, not even one stored as it is: a
        // folder in place is taken for what its index says (restoreFromDirectory())
        writer.putStoredEntry(entryName, *file.second.stored);
    }

    for (const auto& name : dropping) {
        fileWriter->dropFile(std::string(archivePrefix()) + name);
    }

    // A save is one of the batches new content is written in (sec 15.7).
    try {
        flush();
    }
    catch (const Base::Exception& e) {
        FC_ERR("Blob store: " << e.what());
    }
}

void FileBlobManager::writeInlineBlobs(Base::Writer& writer)
{
    if (blobFormat() != BlobFormat::InlineXml) {
        return;
    }

    dropChanged(std::string());
    std::vector<FileBlobHandle> pending = collected();
    if (pending.empty()) {
        return;
    }

    // Same reason as in writeBlobs(): a save under a new name has moved the
    // files, and the view tier is written after this point.
    relocate();

    writer.Stream() << writer.ind() << "<Blobs Count=\"" << pending.size() << "\">\n";
    writer.incInd();
    for (const auto& blob : pending) {
        if (!Base::FileInfo(blob->path()).exists()) {
            std::stringstream str;
            str << "FileBlobManager::writeInlineBlobs(): file '" << blob->path()
                << "' in transient directory doesn't exist.";
            THROWM(Base::FileSystemError, str.str())
        }
        writer.Stream() << writer.ind() << "<Blob hash=\"" << blob->hash() << "\" size=\""
                        << blob->size() << "\">\n";
        writer.insertBinFile(blob->path().c_str());
        writer.Stream() << writer.ind() << "</Blob>\n";
    }
    writer.decInd();
    writer.Stream() << writer.ind() << "</Blobs>\n";
}

void FileBlobManager::restoreInlineBlobs(Base::XMLReader& reader)
{
    reader.readElement("Blobs");
    const int count = reader.getAttributeAsInteger("Count");
    for (int i = 0; i < count; ++i) {
        reader.readElement("Blob");
        const std::string hash = reader.getAttribute("hash");
        const std::string staging = uniquePath("blob.part");
        reader.readBase64(staging.c_str());
        reader.readEndElement("Blob");
        try {
            // Stored under the hash of what actually arrived, not the one the
            // file claims: the properties looking it up were written from the
            // same content, so agreeing with them is what matters.
            // The inline table carries a hash and a size, and nothing that
            // says what the content is -- so the store keeps it unnamed.
            FileBlobHandle blob = adoptFile(staging.c_str(), "");
            if (blob && blob->hash() != hash) {
                FC_WARN("Included file " << hash << " does not match its content");
            }
            hold(blob);
        }
        catch (const Base::Exception& e) {
            FC_ERR("Failed to read included file " << hash << ": " << e.what());
        }
    }
    reader.readEndElement("Blobs");
}

void FileBlobManager::beginRestore(Base::XMLReader& reader)
{
    {
        // Released after the lock, see endRestore()
        std::unordered_map<std::string, FileBlobHandle> kept;
        {
            std::lock_guard<std::mutex> guard(_mutex);
            _pending.clear();
            _restoreNames.clear();
            _unread.clear();
            _restoreClosed = false;
            kept.swap(_keptUnclaimed);
        }
    }

    // An unpacked project keeps its content as ordinary files, so there are no
    // archive entries to claim -- take copies of what is there and be done.
    if (auto* source = reader.getReader()) {
        const std::string dir = source->getDirectory();
        if (!dir.empty()) {
            // The document's own folder is read where it is (sec 38.9); a
            // folder of the store's own -- a version checked out, an anchor
            // recovered -- is copied, since it goes away.
            std::string inPlace;
            {
                std::lock_guard<std::mutex> guard(_mutex);
                inPlace = _inPlaceDir;
            }
            restoreFromDirectory(dir + "/" + archivePrefix(),
                                 !inPlace.empty() && FileHistory::samePath(dir, inPlace));
            return;
        }
    }

    // A zip read through its central directory can be copied whole and its
    // content served from the copy (restoreFromArchive()). Gated on the index,
    // which every save that writes blobs writes first, so a file without one
    // costs no copy.
    std::string archive;
    if (DocumentParams::getArchiveBlobStore()) {
        auto* zip = dynamic_cast<Base::ZipFileReader*>(reader.getReader());
        if (zip && zip->hasEntry(std::string(archivePrefix()) + indexName())) {
            archive = zip->getFileName();
        }
    }

    // ***Served when the index entry is reached, not here.*** The copy could
    // be made now, but the content would then be in the store before
    // Document.xml is parsed -- and a shape property's Restore() ends by
    // asking for its shape, which a blob already present answers with a
    // parse. That is the lazy load undone: it moved 3.3 s of MiSTer's shape
    // parsing into the open. readFiles() drains the unregistered entries before
    // anything else, and the index is written ahead of the content it
    // describes, so reaching it is exactly the moment the content used to
    // arrive.
    //
    // Once the copy is serving, the predicate turns every later blob entry
    // away, so a random-access reader does not even open them. If the copy
    // cannot be made they are read one file each, as before.
    auto served = std::make_shared<bool>(false);
    // The name predicate doubles as the ArchiveFilter: a random-access
    // reader asks it before paying to open an entry.
    auto wanted = [served](const std::string& name) {
        return !*served
            && name.compare(0, std::strlen(archivePrefix()), archivePrefix()) == 0;
    };
    reader.setArchiveHandler(
        [this, wanted, served, archive](const std::string& name, Base::Reader& entry) {
            if (!wanted(name)) {
                return false;
            }
            if (!archive.empty() && name == std::string(archivePrefix()) + indexName()) {
                *served = restoreFromArchive(archive);
                return true;
            }
            try {
                readBlobEntry(name, entry);
            }
            catch (const Base::Exception& e) {
                FC_ERR("Failed to read included file " << name << ": " << e.what());
            }
            return true;
        },
        wanted);
}

void FileBlobManager::readBlobEntry(const std::string& name, Base::Reader& entry)
{
    // The index sits among the content it describes and is claimed with it,
    // so that no other consumer is offered it. It says nothing a restore
    // needs -- identity is the hash in Document.xml -- and is read again from
    // the target directory when the next save needs to know the names there.
    if (name == std::string(archivePrefix()) + indexName()) {
        return;
    }

    const std::string ext = Base::FileInfo(name).extension();

    // ***Read, not extracted.*** sgetn() takes the bytes as they are, where
    // an `entry >> ...` extraction is formatted and its sentry skips leading
    // whitespace: content beginning with any would arrive short, and ASCII
    // BRep begins with a newline. Content addressing turned that from a quiet
    // corruption into a blob whose hash no longer matched what the document
    // referred to (sec 13.7 of docs/FileBlobsManager.md).
    //
    // Held in memory rather than staged in a file, because the bytes are what
    // decides whether anything has to be written at all: an entry the store
    // already holds now costs no file operation, and a new one costs exactly
    // the write. Staging cost a second file create, a read back to hash it, a
    // rename and two permission changes for every entry -- on Windows 61 ms
    // of the 85 an entry took, all of it filesystem round trips.
    constexpr std::size_t inMemoryCap = 16u * 1024u * 1024u;
    std::streambuf* source = entry.rdbuf();
    std::vector<char> chunk(64u * 1024u);
    std::string bytes;
    std::streamsize got = 0;
    while (bytes.size() <= inMemoryCap
           && (got = source->sgetn(chunk.data(),
                                   static_cast<std::streamsize>(chunk.size()))) > 0) {
        bytes.append(chunk.data(), static_cast<std::size_t>(got));
    }

    if (bytes.size() <= inMemoryCap) {
        auto blob = adoptBytes(bytes, ext.c_str());
        FC_TRACE("blob entry " << name << " -> " << (blob ? blob->hash() : std::string("(none)")));
        nameRestored(blob, name);
        hold(std::move(blob));
        return;
    }

    // An included file may be any size, so one too large to hold takes the
    // old path: what was read goes out first and the rest streams after it,
    // then adoptFile() hashes the file and moves it into place. The entry name
    // is still never trusted for anything but the extension -- what the
    // archive claims and what it holds are checked against each other by the
    // hash either way.
    const std::string staging = uniquePath("blob.part");
    {
        Base::ofstream to(Base::FileInfo(staging), std::ios::out | std::ios::binary | std::ios::trunc);
        if (!to) {
            std::stringstream str;
            str << "FileBlobManager: cannot create " << staging;
            THROWM(Base::FileSystemError, str.str())
        }
        to.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        to << source;
    }
    auto blob = adoptFile(staging.c_str(), ext.c_str());
    FC_TRACE("blob entry " << name << " -> " << (blob ? blob->hash() : std::string("(none)")));
    nameRestored(blob, name);
    hold(std::move(blob));
}

bool FileBlobManager::splitArchive(const std::string& archive)
{
    // A document saved as a folder keeps its blobs as files (sec 29.8).
    if (Base::FileInfo(archive).isDir()) {
        restoreFromDirectory(archive + "/" + archivePrefix());
        return true;
    }
    return restoreFromArchive(archive);
}

bool FileBlobManager::readArchiveMember(const std::string& path, const std::string& name,
                                        std::string& bytes)
{
    bytes.clear();
    // A document saved as a folder: the member is a file in it (sec 29.8).
    if (Base::FileInfo(path).isDir()) {
        Base::FileInfo fi(path + "/" + name);
        if (!fi.isFile())
            return false;
        Base::ifstream in(fi, std::ios::in | std::ios::binary);
        if (!in)
            return false;
        bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
        return true;
    }
    BlobArchive archive(path, false);
    const auto& entries = archive.entries();
    for (std::size_t i = 0; i < entries.size(); ++i) {
        if (entries[i].name == name)
            return archive.read(i, bytes);
    }
    return false;
}

std::map<std::string, BlobIndexEntry> FileBlobManager::archiveBlobIndex(const std::string& path,
                                                                      bool* hasIndex)
{
    // A document saved as a folder (docs/TransactionLogJournal.md sec 38.13): its
    // blobs are files, named as the members would be.
    if (Base::FileInfo(path).isDir()) {
        const std::string dir = path + "/" + archivePrefix();
        const auto listed = readIndex(dir + indexName());
        if (hasIndex)
            *hasIndex = Base::FileInfo(dir + indexName()).exists();
        std::map<std::string, BlobIndexEntry> out;
        QDir source(QString::fromUtf8(dir.c_str()));
        for (const QFileInfo& info : source.entryInfoList(QDir::Files)) {
            const std::string member = info.fileName().toUtf8().constData();
            if (member == indexName())
                continue;
            auto it = listed.find(member);
            if (it != listed.end() && !it->second.hash.empty())
                out[member] = it->second;
            else
                out[member].hash = hashFile(info.absoluteFilePath().toUtf8().constData());
        }
        return out;
    }
    BlobArchive archive(path, false);
    const std::string prefix = archivePrefix();
    const std::string index = prefix + indexName();
    const auto& entries = archive.entries();
    std::map<std::string, BlobIndexEntry> listed;
    bool found = false;
    std::string bytes;
    for (std::size_t i = 0; i < entries.size(); ++i) {
        if (entries[i].name != index)
            continue;
        found = true;
        if (archive.read(i, bytes)) {
            std::istringstream in(bytes);
            listed = readIndex(in, path + "/" + index);
        }
        break;
    }
    if (hasIndex)
        *hasIndex = found;
    // What a member holds is taken from the index its save wrote, which a
    // restore does not trust (restoreFromArchive() hashes every member): the
    // caller here decides only what to copy and what to add, and a member
    // the index does not list is hashed as a restore would.
    std::map<std::string, BlobIndexEntry> out;
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const auto& name = entries[i].name;
        if (name.compare(0, prefix.size(), prefix) != 0 || name == index)
            continue;
        const std::string member = name.substr(prefix.size());
        auto it = listed.find(member);
        if (it != listed.end() && !it->second.hash.empty()) {
            out[member] = it->second;
            continue;
        }
        if (archive.read(i, bytes))
            out[member].hash = hashBytes(bytes);
    }
    return out;
}

void FileBlobManager::rewriteArchive(
    const std::string& path, const std::string& target,
    const std::map<std::string, std::string>& replace,
    const std::set<std::string>& drop,
    const std::vector<std::pair<std::string, FileBlobHandle>>& add) const
{
    BlobArchive archive(path, false);
    Base::FileInfo out(target);
    {
        Base::ofstream file(out, std::ios::out | std::ios::binary);
        if (!file.is_open())
            THROWM(Base::FileException, "Failed to open file", out);
        Base::ZipWriter writer(file);
        writer.setComment("FreeCAD Document");
        writer.setLevel(Base::clamp<int>(DocumentParams::getCompressionLevel(),
                                         Z_NO_COMPRESSION, Z_BEST_COMPRESSION));
        const auto& entries = archive.entries();
        for (std::size_t i = 0; i < entries.size(); ++i) {
            const auto& name = entries[i].name;
            if (drop.count(name))
                continue;
            auto it = replace.find(name);
            if (it != replace.end()) {
                writer.putNextEntry(name.c_str());
                writer.Stream().write(it->second.data(),
                                      static_cast<std::streamsize>(it->second.size()));
                continue;
            }
            BlobRawMember member;
            if (!archive.readRaw(i, member))
                THROWM(Base::FileSystemError, "cannot read " + name + " of " + path)
            Base::Writer::RawEntry raw;
            raw.method = member.method;
            raw.crc = member.crc;
            raw.size = member.size;
            raw.data = member.data.data();
            raw.compressedSize = member.data.size();
            if (writer.putRawEntry(name.c_str(), raw))
                continue;
            std::string bytes;
            if (!decodeMember(member, bytes))
                THROWM(Base::FileSystemError, "cannot decode " + name + " of " + path)
            writer.putNextEntry(name.c_str());
            writer.Stream().write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        }
        for (const auto& a : add) {
            const std::string name = std::string(archivePrefix()) + a.first;
            const FileBlob& blob = *a.second;
            if (blob.inPack()) {
                auto member = readMember(blob);
                if (!member)
                    THROWM(Base::FileSystemError, "cannot read blob " + blob.hash())
                Base::Writer::RawEntry raw;
                raw.method = member->method;
                raw.crc = member->crc;
                raw.size = member->size;
                raw.data = member->data.data();
                raw.compressedSize = member->data.size();
                if (writer.putRawEntry(name.c_str(), raw))
                    continue;
            }
            std::string bytes;
            if (!blob.read(bytes))
                THROWM(Base::FileSystemError, "cannot read blob " + blob.hash())
            writer.putNextEntry(name.c_str());
            writer.Stream().write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        }
        writer.writeFiles();
        int error = 0;
        if (!writer.closeWhole(file, out, error)) {
            const std::string what = sentence(QT_TRANSLATE_NOOP("App", "Not written: %1. File"),
                                              {App::whyNotWhole(error)});
            THROWM(Base::FileException, what.c_str(), out);
        }
    }
    archive.close();
}

namespace
{
/// What there is of an entry that is not the content it should be, for the
/// saves to write as it was; `there`: `member` is its bytes
std::shared_ptr<const Base::StoredEntry> storedAsItIs(const std::string& source,
                                                      const std::string& name, bool there,
                                                      BlobRawMember& member)
{
    if (there) {
        auto raw = std::make_shared<Base::StoredEntry>();
        raw->method = member.method;
        raw->crc = member.crc;
        raw->size = member.size;
        raw->data = std::move(member.data);
        return raw;
    }
    // Its own header is damaged, and the data behind it may be whole: a save
    // writes them with a sound one (register 1341)
    try {
        return Base::ZipFileReader(source).storedEntry(name);
    }
    catch (const Base::MemoryException&) {
        throw;
    }
    catch (const Base::Exception& e) {
        // Its list was read a moment ago
        e.ReportException();
        return Base::ZipFileReader::laterEntry(source, name);
    }
}
}  // namespace

void FileBlobManager::setOriginal(const std::string& archive)
{
    _original.reset();
    if (!archive.empty() && Base::FileInfo(archive).isFile()) {
        _original = std::make_unique<Original>();
        _original->path = archive;
    }
}

bool FileBlobManager::isOriginalHeld() const
{
    return _original && _original->held;
}

FileBlobHandle FileBlobManager::fromOriginal(const std::string& hash)
{
    if (!_original) {
        return {};
    }
    auto& from = *_original;
    // A scanner looks at files just after a crash. Waited for as any other, and asked
    // again with the next content: only what was read is known (register 1622)
    const auto isHeld = [&from]() {
        const Base::FileInfo file(from.path);
        const auto opens = [&file]() {
            return bool(Base::ifstream(file, std::ios::in | std::ios::binary));
        };
        bool free = opens();
        for (HoldWait wait; !free && file.exists() && wait.again();) {
            free = opens();
        }
        const bool held = !free && file.exists();
        if (held && !from.held) {
            FC_WARN("'" << from.path << "' cannot be read now: another program may have it open");
            CrashRecovery::held(from.path);
        }
        else if (!held && from.held) {
            CrashRecovery::held({});
        }
        from.held = held;
        return held;
    };
    // Not held open from one look to the next: Windows replaces no file that is
    struct Close
    {
        Original& from;
        ~Close()
        {
            if (from.archive) {
                from.archive->close();
            }
        }
    } close {from};
    const std::string prefix = archivePrefix();
    // Also one that was looked at, and held since: let go, what it has is there again
    if ((!from.looked || from.held) && isHeld()) {
        return {};
    }
    if (!from.looked) {
        from.looked = true;
        try {
            from.archive = std::make_shared<BlobArchive>(from.path, false);
        }
        catch (const Base::MemoryException&) {
            throw;
        }
        catch (const Base::Exception& e) {
            FC_WARN("Cannot look for included files in " << from.path << " (" << e.what() << ")");
        }
        const std::string index = prefix + indexName();
        std::map<std::string, std::size_t> places;
        std::string bytes;
        std::map<std::string, BlobIndexEntry> listed;
        const std::size_t count = from.archive ? from.archive->entries().size() : 0;
        for (std::size_t i = 0; i < count; ++i) {
            const auto& name = from.archive->entries()[i].name;
            if (name == index && from.archive->read(i, bytes)) {
                std::istringstream in(bytes);
                listed = readIndex(in, from.path + "/" + index);
            }
            else if (name.compare(0, prefix.size(), prefix) == 0) {
                places[name.substr(prefix.size())] = i;
            }
        }
        for (const auto& entry : listed) {
            const auto place = places.find(entry.first);
            if (place != places.end()) {
                from.entries.emplace(entry.second.hash, place->second);
            }
        }
    }
    const auto entry = from.entries.find(hash);
    // Who asks again is told the same (lostFile())
    if (entry == from.entries.end() || lostFile(hash).unreadable) {
        return {};
    }
    const std::string name = from.archive->entries()[entry->second].name;
    auto member = std::make_shared<BlobRawMember>();
    std::string bytes;
    bool there = from.archive->readRaw(entry->second, *member);
    if (!there) {
        if (isHeld()) {
            return {};
        }
        there = from.archive->readRaw(entry->second, *member);
    }
    if (there && decodeMember(*member, bytes) && hashBytes(bytes) == hash) {
        return adoptBytes(bytes, Base::FileInfo(name).extension().c_str());
    }
    FC_ERR("Failed to read included file " << name << " from " << from.path);
    unreadRestored(name.substr(prefix.size()), hash,
                   storedAsItIs(from.path, name, there, *member));
    return {};
}

bool FileBlobManager::restoreFromArchive(const std::string& source)
{
    FC_TIME_INIT(tSplit);

    // Read in place and split into segments (sec 15.10), never served from
    // the file itself: the next save of the document replaces it while its
    // content is still referred to.
    std::shared_ptr<BlobArchive> archive;
    try {
        archive = std::make_shared<BlobArchive>(source, false);
    }
    catch (const Base::Exception& e) {
        FC_WARN("Cannot read included files out of " << source << " (" << e.what()
                                                     << "), reading them one at a time");
        return false;
    }

    const std::string prefix = archivePrefix();
    const std::string index = prefix + indexName();
    std::size_t served = 0;
    std::string bytes;
    const auto& entries = archive->entries();
    // What each should hold: how one that is damaged is told, and whose it is
    std::map<std::string, BlobIndexEntry> listed;
    for (std::size_t i = 0; i < entries.size(); ++i) {
        if (entries[i].name == index && archive->read(i, bytes)) {
            std::istringstream from(bytes);
            listed = readIndex(from, source + "/" + index);
        }
    }
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const auto& entry = entries[i];
        // The index describes the content rather than being any; see
        // readBlobEntry().
        if (entry.name.compare(0, prefix.size(), prefix) != 0 || entry.name == index) {
            continue;
        }
        // Every member is decoded and hashed now: identity is what the archive
        // holds, never what an entry's name claims, and MiSTer's 87 MB of it
        // costs a fraction of a second. The member itself is copied raw.
        auto member = std::make_shared<BlobRawMember>();
        const bool there = archive->readRaw(i, *member);
        const bool decoded = there && decodeMember(*member, bytes);
        const std::string hash = decoded ? hashBytes(bytes) : std::string();
        const auto should = listed.find(entry.name.substr(prefix.size()));
        if (!decoded || (should != listed.end() && should->second.hash != hash)) {
            FC_ERR("Failed to read included file " << entry.name << " from " << source);
            if (should != listed.end()) {
                unreadRestored(should->first, should->second.hash,
                               storedAsItIs(source, entry.name, there, *member));
            }
            continue;
        }
        std::string ext = Base::FileInfo(entry.name).extension();
        if (!isPlainExtension(ext)) {
            ext.clear();
        }
        member->name = hash + (ext.empty() ? "" : "." + ext);
        FileBlobHandle blob;
        try {
            blob = adoptMember(hash, bytes, member, ext.c_str());
        }
        catch (const Base::FileSystemError& e) {
            // No room for a large one's file: held in memory as it was read,
            // not a document that does not open for it (register 1008). A
            // history past the bound is left where it is, and said to be; what
            // else is in the file the document cannot be without.
            if (entry.name == prefix + Document::historyFileName()
                && !mayHold(member->data.size())) {
                FC_ERR("The history in " << source << " is not read: " << e.what());
                continue;
            }
            FC_WARN("Included file " << entry.name << " is held in memory: " << e.what());
            blob = adoptMember(hash, bytes, member, ext.c_str(), true);
        }
        nameRestored(blob, entry.name);
        hold(std::move(blob));
        ++served;
    }
    archive->close();
    archive.reset();

    // The last batch; earlier ones were written as they filled a segment.
    try {
        flush();
    }
    catch (const Base::Exception& e) {
        FC_ERR("Blob store: " << e.what());
    }
    FC_DURATION_DECL_INIT(dSplit);
    FC_DURATION_PLUS(dSplit, tSplit);
    FC_LOG("blob store " << source << ": " << served << " entries split into the pack store, "
                         << dSplit.count() << "s");
    return true;
}

void FileBlobManager::restoreFromDirectory(const std::string& dir, bool inPlace)
{
    QDir source(QString::fromUtf8(dir.c_str()));
    if (!source.exists()) {
        return;
    }
    // In place (sec 38.9): the index says what each file holds, so nothing
    // is read. A file it does not name is hashed where it is.
    const auto index = readIndex(dir + indexName());
    if (inPlace) {
        std::lock_guard<std::mutex> guard(_mutex);
        _untold = {};
    }
    // Canonical, so that copyIn() and settleInPlace() compare paths as text.
    const std::string canonical = inPlace ? FileHistory::canonicalPath(dir) : std::string();
    const QFileInfo store(source.absolutePath());
    Base::InnerFolder folder(store.absolutePath().toUtf8().constData());
    const std::string within = std::string(store.fileName().toUtf8().constData()) + "/";
    for (const QFileInfo& info : source.entryInfoList(QDir::Files)) {
        // The document's folder has its files: none is read through a link
        // that leads out of it
        if (!folder.has(within + info.fileName().toUtf8().constData())) {
            FC_ERR("Not a file of this document's folder: "
                   << info.absoluteFilePath().toUtf8().constData());
            continue;
        }
        if (info.fileName() == QString::fromUtf8(indexName())) {
            // Describes the content rather than being any; see readBlobEntry().
            continue;
        }
        // One that could not be read when it was saved (writeBlobs())
        const std::string whole = info.fileName().toUtf8().constData();
        const std::string mark = Base::StoredEntry::folderName({});
        if (whole.size() > mark.size()
            && whole.compare(whole.size() - mark.size(), mark.size(), mark) == 0) {
            const std::string name = whole.substr(0, whole.size() - mark.size());
            auto found = index.find(name);
            if (found != index.end()) {
                try {
                    unreadRestored(name, found->second.hash,
                                   Base::ZipFileReader(dir + whole)
                                       .storedEntry(archivePrefix() + name));
                }
                catch (const Base::Exception& e) {
                    e.ReportException();
                }
                continue;
            }
        }
        if (inPlace) {
            const std::string name = info.fileName().toUtf8().constData();
            const std::string path = canonical + "/" + name;
            auto found = index.find(name);
            std::string hash;
            if (found != index.end()) {
                hash = found->second.hash;
            }
            else if (lookAtFile(path, hash) != FileLook::Read) {
                // Neither it nor the index says what it is: not now, which is
                // not to be without it
                FC_WARN("'" << archivePrefix() << name << "' cannot be read now: another program "
                        "may have it open");
                std::lock_guard<std::mutex> guard(_mutex);
                _untold.dir = canonical;
                _untold.names.insert(name);
                _staying.insert(name);
                continue;
            }
            FileBlobHandle blob =
                adoptInPlace(path, hash, static_cast<uint64_t>(info.size()));
            nameRestored(blob, name);
            hold(std::move(blob));
            continue;
        }
        try {
            // insertFile() copies: the files belong to the project directory
            // and must stay in it. A checkout under the transient directory
            // names its files neutrally (entry 206): the name the index and
            // the referrers know is the one before the suffix, and the type
            // is read from it, not from the suffix.
            const std::string path = info.absoluteFilePath().toUtf8().constData();
            std::string name = info.fileName().toUtf8().constData();
            const std::string suffix = neutralSuffix();
            const char* ext = nullptr;
            std::string stored;
            if (name.size() > suffix.size()
                    && name.compare(name.size() - suffix.size(), suffix.size(), suffix) == 0) {
                name.erase(name.size() - suffix.size());
                stored = storedExtension(path);
                ext = stored.c_str();
            }
            FileBlobHandle blob = insertFile(path.c_str(), ext);
            const auto should = index.find(name);
            if (blob && should != index.end() && should->second.hash != blob->hash()) {
                FC_ERR("Failed to read included file " << name << ": it is damaged");
                unreadRestored(name, should->second.hash, storedEntry(blob));
                continue;
            }
            nameRestored(blob, name);
            hold(std::move(blob));
        }
        catch (const Base::Exception& e) {
            FC_ERR("Failed to read included file " << info.fileName().toStdString() << ": "
                                                   << e.what());
        }
    }
}

FileBlobHandle FileBlobManager::adoptInPlace(const std::string& path, const std::string& hash,
                                             uint64_t size)
{
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _blobs.find(hash);
    if (it != _blobs.end()) {
        if (auto existing = it->second.lock()) {
            if (existing->_untold.load(std::memory_order_acquire) || existing->isNowhere()) {
                existing->_path = path;
                existing->_size = size;
                existing->_ext = storedExtension(path);
                existing->found();
                return existing;
            }
            // Its own file is another one by now, and this one has the content
            if (existing->inPlace() && existing->_path != path && !existing->holds()) {
                existing->_path = path;
            }
            return existing;
        }
    }
    FileBlobHandle blob = make(hash, path, size);
    blob->_inPlace.store(true, std::memory_order_release);
    return blob;
}

bool FileBlobManager::readUntold()
{
    Untold untold;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        if (_untold.names.empty()) {
            return true;
        }
        untold = _untold;
    }
    bool refused = false;
    const auto index = readIndex(untold.dir + "/" + indexName(), &refused);
    if (refused) {
        // Asked for each value there is, and each time all the files are tried
        const auto now = std::chrono::steady_clock::now();
        std::lock_guard<std::mutex> guard(_mutex);
        if (now - _untoldTried < std::chrono::seconds(1)) {
            return false;
        }
        _untoldTried = now;
    }
    std::set<std::string> left;
    for (const auto& name : untold.names) {
        const std::string path = untold.dir + "/" + name;
        std::string hash;
        auto found = index.find(name);
        if (found != index.end()) {
            hash = found->second.hash;
        }
        else {
            const FileLook look = lookAtFile(path, hash);
            if (look == FileLook::Gone) {
                continue;
            }
            if (look == FileLook::Refused) {
                left.insert(name);
                continue;
            }
        }
        // Held by the values that wait for it, where there are any; else the save
        // leaves it where it is (_staying)
        nameRestored(adoptInPlace(path, hash,
                                  static_cast<uint64_t>(Base::FileInfo(path).size())),
                     name);
    }
    // Let go of after the lock, which the last handle of a blob takes
    std::vector<FileBlobHandle> looked;
    bool nowhere = false;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        if (_untold.dir != untold.dir) {
            return _untold.names.empty();
        }
        _untold.names = std::move(left);
        if (!_untold.names.empty()) {
            return false;
        }
        // All are told, and it is none of them: the document has it not
        for (auto& entry : _blobs) {
            looked.push_back(entry.second.lock());
            const FileBlobHandle blob = looked.back();
            if (blob && blob->_untold.load(std::memory_order_acquire)) {
                blob->_nowhere.store(true, std::memory_order_release);
                blob->_untold.store(false, std::memory_order_release);
                nowhere = true;
            }
        }
    }
    if (nowhere) {
        // Its values are told by the document, on its thread: whoever asked may be
        // a worker, or in the middle of a value
        _someNowhere = true;
        changedOutside();
    }
    return true;
}

FileBlobHandle FileBlobManager::untold(const std::string& hash)
{
    if (auto blob = find(hash)) {
        return blob;
    }
    std::lock_guard<std::mutex> guard(_mutex);
    if (_untold.names.empty()) {
        return {};
    }
    // A name no file has, and that says which it is
    FileBlobHandle blob = make(hash, _untold.dir + "/" + hash, 0);
    blob->_inPlace.store(true, std::memory_order_release);
    blob->_untold.store(true, std::memory_order_release);
    return blob;
}

std::string FileBlobManager::nameInFolder(const FileBlob& blob)
{
    return archivePrefix()
        + (blob._untold.load(std::memory_order_acquire) ? std::string(indexName())
                                                        : Base::FileInfo(blob._path).fileName());
}

void FileBlobManager::holdFolderBlobs(const std::string& folder)
{
    restoreFromDirectory(folder + "/" + archivePrefix(), true);
}

std::map<long, std::vector<std::string>> FileBlobManager::takeRestoredReferences()
{
    std::map<long, std::vector<std::string>> out;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        out.swap(_restoredRefs);
    }
    for (auto& entry : out) {
        std::sort(entry.second.begin(), entry.second.end());
        entry.second.erase(std::unique(entry.second.begin(), entry.second.end()),
                           entry.second.end());
    }
    return out;
}

std::map<long, std::vector<std::string>> FileBlobManager::referencesByObject() const
{
    std::map<long, std::vector<std::string>> out;
    std::lock_guard<std::mutex> guard(_mutex);
    for (const auto& entry : _saveRefs) {
        for (const auto& referrer : entry.second) {
            out[referrer.id].push_back(entry.first + " " + referrer.name);
        }
    }
    for (auto& entry : out) {
        std::sort(entry.second.begin(), entry.second.end());
    }
    return out;
}

void FileBlobManager::setDeflate(bool on)
{
    _deflate.store(on, std::memory_order_relaxed);
}

bool FileBlobManager::deflates() const
{
    return _deflate.load(std::memory_order_relaxed);
}

void FileBlobManager::readInPlace(const std::string& dir)
{
    std::lock_guard<std::mutex> guard(_mutex);
    _inPlaceDir = dir;
}

size_t FileBlobManager::inPlaceCount() const
{
    size_t count = 0;
    for (const auto& blob : blobs()) {
        if (blob->inPlace()) {
            ++count;
        }
    }
    return count;
}

FileBlobHandle FileBlobManager::blobInPlace(const std::string& path)
{
    const std::string file = FileHistory::canonicalPath(path);
    const std::string hash = hashFile(file.c_str());
    if (hash.empty()) {
        return {};
    }
    return adoptInPlace(file, hash, static_cast<uint64_t>(Base::FileInfo(file).size()));
}

bool FileBlobManager::sayOnce(const std::string& key)
{
    std::lock_guard<std::mutex> guard(_mutex);
    return _saidOutside.insert(key).second;
}

bool FileBlobManager::wasSaid(const std::string& path)
{
    std::lock_guard<std::mutex> guard(_mutex);
    return std::any_of(_saidOutside.begin(), _saidOutside.end(), [&path](const std::string& key) {
        const auto at = key.find(' ');
        return at != std::string::npos && key.compare(at + 1, path.size(), path) == 0;
    });
}

std::string FileBlobManager::changedText(const FileBlob& blob, bool advice)
{
    // As it stands in the folder: blobs/<name>
    const Base::FileInfo file(blob._path);
    std::string text = "'" + (archivePrefix() + file.fileName()) + "' was "
        + (file.exists() ? "changed" : "removed") + " by another program";
    if (advice) {
        text += ": what it was is no longer to be had. Put the older file back there, from git for "
                "one, and try again";
    }
    return text;
}

std::string FileBlobManager::refusedText(const FileBlob& blob)
{
    return "'" + nameInFolder(blob)
        + "' cannot be read now: another program may have it open, or the folder is not to be "
          "reached. Try again once it can be read";
}

std::string FileBlobManager::notSavedText(const FileBlob& blob)
{
    return sentence(QT_TRANSLATE_NOOP(
                        "App", "Not saved: '%1' cannot be read now: another program may have it "
                        "open, or the folder is not to be reached. Try again once it can be read"),
                    {nameInFolder(blob)});
}

namespace
{
/// Whether <folder>/blobs/<name> lies in that folder still: a link in its
/// place that leads out of it is no file of the document (register 1359)
bool isInItsFolder(const std::string& path)
{
    const Base::FileInfo file(path);
    const Base::FileInfo store(file.dirPath());
    return Base::InnerFolder(store.dirPath()).has(store.fileName() + "/" + file.fileName());
}
}  // namespace

FileBlobHandle FileBlobManager::nowInPlace(const FileBlobHandle& blob, bool quietly)
{
    if (!blob || blob->holds()) {
        return blob;
    }
    if (blob->_nowhere) {
        // No other program took it away. A value is told so in a pass that does
        // (giveUpNowhere()), and is left alone in one that began too early; a
        // shape finds it as it is read, and says so itself
        return _givingUp || quietly ? FileBlobHandle() : blob;
    }
    const std::string path = blob->_path;
    FileBlobHandle now;
    std::string hash;
    if (isInItsFolder(path) && lookAtFile(path, hash) == FileLook::Refused) {
        // Changed, and nobody can say to what: taken at the next need
        std::lock_guard<std::mutex> guard(_mutex);
        _refusedPaths.insert(path);
        return blob;
    }
    noteChangedFile(blob);
    _took = true;
    if (!hash.empty()) {
        now = adoptInPlace(path, hash, static_cast<uint64_t>(Base::FileInfo(path).size()));
    }
    if (sayOnce("now " + path + " " + hash)) {
        FC_WARN(changedText(*blob, false) << (now ? ": the document takes it as it is now"
                                                  : ": the document has it no more"));
    }
    if (quietly) {
        _takenAtOpen = true;
        changedOutside();
    }
    return now;
}

FileBlobHandle FileBlobManager::putBackOf(const FileBlobHandle& blob,
                                          const PropertyContainer* container)
{
    if (!blob || blob->holds()) {
        return blob;
    }
    const Document* doc = nullptr;
    if (auto obj = Base::freecad_dynamic_cast<const DocumentObject>(container)) {
        doc = obj->getDocument();
    }
    else {
        doc = Base::freecad_dynamic_cast<const Document>(container);
    }
    // A view provider's, too: whoever changes it, an undo does it of its
    // document
    // Cancelled is not undone: what a step had before it is the present value
    const auto undoes = [](const Document* which) {
        return which->isPerformingTransaction() && !which->isRollingBack();
    };
    bool back = doc && undoes(doc);
    if (!doc) {
        for (auto other : GetApplication().getDocuments()) {
            back = back || undoes(other);
        }
    }
    if (!back) {
        return nowInPlace(blob);
    }
    noteChangedFile(blob);
    if (sayOnce("before " + blob->_path + " " + blob->_hash)) {
        FC_WARN(changedText(*blob, true));
    }
    return {};
}

void FileBlobManager::changedOutside()
{
    if (_outsidePosted.exchange(true)) {
        return;
    }
    Document::postOutsideEdits();
}

void FileBlobManager::visit(BlobReferrerProperty& referrer, const DocumentObject* object)
{
    if (_taking) {
        if (_givingUp) {
            giveUpNowhere(referrer);
        }
        _took = false;
        referrer.takeOutsideEdits(*this);
        if (_took.exchange(false)) {
            const auto prop = dynamic_cast<const Property*>(&referrer);
            const auto owner = prop
                ? Base::freecad_dynamic_cast<const DocumentObject>(prop->getContainer())
                : nullptr;
            if (owner && owner->getDocument()) {
                owner->getDocument()->noteTakenOutside(*owner);
            }
        }
    }
    else {
        referrer.collectBlobs(*this, object);
    }
}

bool FileBlobManager::takenAtOpen()
{
    _outsidePosted = false;
    return _takenAtOpen.exchange(false);
}

void FileBlobManager::takeOutsideEdits(bool on)
{
    _taking = on;
    if (on) {
        // Before the first value is asked, which would find it out: it was emptied
        // then, as if another program had taken its file away
        readUntold();
    }
    // Every value there is, is asked in one pass
    _givingUp = on && _someNowhere.exchange(false);
    if (on) {
        std::lock_guard<std::mutex> guard(_mutex);
        _refusedPaths.clear();
    }
}

void FileBlobManager::keepAll()
{
    _keepAll = true;
}

void FileBlobManager::clearLeftOut()
{
    std::lock_guard<std::mutex> guard(_mutex);
    _leftOut.clear();
}

FilesNotRead FileBlobManager::findNotRead(const std::string& folder, bool leaveOut)
{
    std::string own;
    std::map<std::string, BlobIndexEntry> previous;
    if (!folder.empty()) {
        own = FileHistory::canonicalPath(folder) + "/" + archivePrefix();
        previous = readIndex(own + indexName());
    }
    std::set<std::string> refused;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        refused = _refusedPaths;
    }
    FilesNotRead found;
    for (const auto& blob : collected()) {
        if (!blob->inPlace()
            || !((refused.count(blob->_path) && !blob->holds()) || blob->isRefused())) {
            continue;
        }
        const std::string name = Base::FileInfo(blob->_path).fileName();
        if (!own.empty() && blob->_path == own + name && !blob->_untold) {
            // One of this folder stays where it is, and so does its line in the index
            const auto it = previous.find(name);
            if (it != previous.end() && it->second.hash == blob->hash()
                && Base::FileInfo(blob->_path).exists()) {
                continue;
            }
        }
        std::vector<BlobReferrer> referrers;
        {
            std::lock_guard<std::mutex> guard(_mutex);
            const auto it = _saveRefs.find(blob->hash());
            if (it != _saveRefs.end()) {
                referrers = it->second;
            }
            if (leaveOut) {
                _leftOut.insert(blob->hash());
            }
        }
        if (referrers.empty()) {
            ++found.older;
        }
        else {
            found.files.push_back({nameInFolder(*blob), std::move(referrers)});
        }
        if (leaveOut) {
            dropReferenced(blob);
        }
    }
    std::sort(found.files.begin(), found.files.end(),
              [](const auto& a, const auto& b) { return a.name < b.name; });
    return found;
}

bool FileBlobManager::isLeftOut(const FileBlobHandle& blob) const
{
    std::lock_guard<std::mutex> guard(_mutex);
    return blob && _leftOut.count(blob->hash()) != 0;
}

void FileBlobManager::checkTaken()
{
    if (!_passedOver) {
        return;
    }
    for (const auto& blob : collected()) {
        if (!blob->inPlace() || blob->holds()) {
            continue;
        }
        {
            // What the history alone names is older, and has no referrer
            std::lock_guard<std::mutex> guard(_mutex);
            if (!_saveRefs.count(blob->hash())) {
                continue;
            }
        }
        changedOutside();
        THROWM(Base::RuntimeError,
               Base::FileInfo(blob->_path).exists()
                   ? sentence(QT_TRANSLATE_NOOP(
                                  "App", "Not saved: '%1' was changed by another program, and the "
                                  "document cannot take that in while it is recomputed, or while a "
                                  "step of it is closed or undone. Save it again after that"),
                              {archivePrefix() + Base::FileInfo(blob->_path).fileName()})
                   : sentence(QT_TRANSLATE_NOOP(
                                  "App", "Not saved: '%1' was removed by another program, and the "
                                  "document cannot take that in while it is recomputed, or while a "
                                  "step of it is closed or undone. Save it again after that"),
                              {archivePrefix() + Base::FileInfo(blob->_path).fileName()}))
    }
}

void FileBlobManager::dropChanged(const std::string& own)
{
    for (const auto& blob : collected()) {
        if (!blob->inPlace()) {
            continue;
        }
        const bool here = !own.empty() && blob->_path.compare(0, own.size(), own) == 0;
        if (blob->holds()) {
            // One of this folder stays where it is
            if (!here && blob->isRefused()) {
                THROWM(Base::FileSystemError, notSavedText(*blob))
            }
            continue;
        }
        if (here) {
            // Changed to nobody knows what (findNotRead()): the next open takes it
            std::lock_guard<std::mutex> guard(_mutex);
            if (_refusedPaths.count(blob->_path)) {
                continue;
            }
        }
        // The present values took what is there now, or the save was refused
        // (checkTaken()): this is an older one, that the history names
        if (!here || sayOnce("gone " + blob->_path + " " + blob->hash())) {
            FC_WARN(changedText(*blob, false) << ": what it was is not in what is saved");
        }
        dropReferenced(blob);
    }
}

FileBlobHandle FileBlobManager::whole(FileBlobHandle blob, const std::string& bytes,
                                      const std::string& ext)
{
    // Also where its file cannot be read now: the bytes are here, and a save needs
    // no file for them
    const bool refused = blob && blob->isRefused();
    if (blob && blob->inPlace() && (refused || !blob->holds())) {
        if (!refused && !blob->isNowhere()) {
            noteChangedFile(blob);
        }
        const std::string plain = !ext.empty() && ext[0] == '.' ? ext.substr(1) : ext;
        if (isPlainExtension(plain)) {
            // One that was waited for has no file yet to say what it is
            std::lock_guard<std::mutex> guard(_mutex);
            if (blob->_ext.empty()) {
                blob->_ext = plain;
            }
        }
        // One thread puts it back
        std::lock_guard<std::mutex> once(_materializeMutex);
        if (blob->inPlace()) {
            putBack(blob, bytes);
        }
    }
    return blob;
}

void FileBlobManager::noteChangedFile(const FileBlobHandle& blob)
{
    std::lock_guard<std::mutex> guard(_mutex);
    if (blob->inPlace()) {
        _changedFiles.insert(blob->_path);
    }
}

bool FileBlobManager::putBack(const FileBlobHandle& blob, const std::string& bytes)
{
    const std::string ext = blob->extension();
    std::string copy;
    try {
        copy = writeNewFile(bytes, ext.c_str());
    }
    catch (const Base::Exception& e) {
        // No room: the folder it was in may be gone by the next save, so it is
        // held in memory (register 1008)
        auto member = encodeMember(bytes, blob->hash() + (ext.empty() ? "" : "." + ext),
                                   deflates());
        if (!mayHold(member->data.size())) {
            FC_ERR("Included file " << blob->hash() << ": " << e.what());
            return false;
        }
        FC_WARN("Included file " << blob->hash() << " is held in memory: " << e.what());
        std::lock_guard<std::mutex> guard(_mutex);
        blob->_ext = ext;
        blob->_packed = true;
        blob->_segment = 0;
        noteUnflushed(blob->hash(), std::move(member));
        blob->_materialized.store(false, std::memory_order_release);
        // Its path is given up before it is said to be ours: release() deletes
        // the file of what is, and this one may be another folder's
        if (!blob->inPlace() && !blob->_path.empty())
            Base::FileInfo(blob->_path).deleteFile();
        blob->_path.clear();
        blob->_size = bytes.size();
        blob->_inPlace.store(false, std::memory_order_release);
        blob->found();
        return true;
    }
    std::lock_guard<std::mutex> guard(_mutex);
    blob->_path = copy;
    blob->_size = bytes.size();
    blob->_inPlace.store(false, std::memory_order_release);
    blob->found();
    blob->_materialized.store(true, std::memory_order_release);
    return true;
}

void FileBlobManager::copyIn(const std::string& path)
{
    // An in-place blob's path is canonical (restoreFromDirectory()).
    const std::string target = FileHistory::canonicalPath(path);
    for (const auto& blob : blobs()) {
        if (!blob->inPlace() || blob->_path != target) {
            continue;
        }
        // Another thread may copy it in too; one copy is kept.
        std::lock_guard<std::mutex> once(_materializeMutex);
        if (!blob->inPlace()) {
            continue;
        }
        std::string bytes;
        if (!blob->read(bytes)) {
            // Another program's by now. Said where what it was is asked for
            FC_LOG("Included file " << blob->hash() << " cannot be read from " << path
                   << " to keep it");
            continue;
        }
        putBack(blob, bytes);
    }
}

void FileBlobManager::copyInNames(const std::string& dir, const std::vector<std::string>& names)
{
    for (const auto& name : names) {
        copyIn(dir + name);
    }
}

void FileBlobManager::settleInPlace(const std::string& folder)
{
    const std::string dir =
        folder.empty() ? std::string() : FileHistory::canonicalPath(folder) + "/" + archivePrefix();
    std::map<std::string, std::string> byHash;
    if (!dir.empty()) {
        for (const auto& entry : readIndex(dir + indexName())) {
            byHash.emplace(entry.second.hash, entry.first);
        }
    }
    for (const auto& blob : blobs()) {
        if (!blob->inPlace()) {
            continue;
        }
        if (!dir.empty() && blob->_path.compare(0, dir.size(), dir) == 0) {
            continue;
        }
        auto found = byHash.find(blob->hash());
        if (found != byHash.end() && Base::FileInfo(dir + found->second).exists()) {
            std::lock_guard<std::mutex> guard(_mutex);
            blob->_path = dir + found->second;
            continue;
        }
        copyIn(blob->_path);
    }
}

void FileBlobManager::hold(FileBlobHandle blob)
{
    if (!blob) {
        return;
    }
    // Replaced entry released after the lock, see beginSave().
    FileBlobHandle expiring;
    std::lock_guard<std::mutex> guard(_mutex);
    auto& slot = _restoreHold[blob->hash()];
    expiring = std::move(slot);
    slot = std::move(blob);
}

namespace
{
/// Object.Property, as the restore records name a referrer
std::string nameOfReferrer(BlobReferrerProperty* referrer)
{
    auto prop = dynamic_cast<Property*>(referrer);
    if (!prop) {
        return "a property";
    }
    const std::string name = prop->getName() ? prop->getName() : "";
    auto container = prop->getContainer();
    if (auto obj = Base::freecad_dynamic_cast<DocumentObject>(container)) {
        const char* object = obj->getNameInDocument();
        return (object ? std::string(object) + "." : std::string()) + name;
    }
    if (!container || container->isDerivedFrom(Document::getClassTypeId())) {
        return name;
    }
    // A view provider's, as Object.ViewObject.Property: its own name alone
    // reads as the document's
    std::string owner = container->getFullName();
    owner.erase(0, owner.find('#') + 1);
    return owner + "." + name;
}

}  // namespace

void BlobReferrerProperty::heldBlobs(std::vector<FileBlobHandle>& blobs) const
{
    auto prop = dynamic_cast<const Property*>(this);
    auto& manager = FileBlobManager::managerFor(prop ? prop->getContainer() : nullptr);
    BlobRecorder recorder(&manager);
    collectBlobs(manager, nullptr);
    blobs.insert(blobs.end(), recorder.blobs().begin(), recorder.blobs().end());
}

void FileBlobManager::giveUpNowhere(BlobReferrerProperty& referrer)
{
    if (dynamic_cast<PropertyHistory*>(&referrer)) {
        return;    // a copy is without it (dispatchPending())
    }
    std::vector<FileBlobHandle> held;
    referrer.heldBlobs(held);
    std::set<std::string> gone;
    for (const auto& blob : held) {
        if (blob && blob->_nowhere.load(std::memory_order_acquire)) {
            gone.insert(blob->hash());
        }
    }
    if (gone.empty()) {
        return;
    }
    const std::string name = nameOfReferrer(&referrer);
    for (const auto& hash : gone) {
        // No value change: the end of a restore that had to wait
        if (referrer.blobUnavailable()) {
            FC_WARN("Included file " << hash << " is missing from the document; it was stood in "
                    "for in " << name);
            continue;
        }
        noteLost(hash);
        referrer.blobNotThere(lostFile(hash));
        {
            std::lock_guard<std::mutex> guard(_mutex);
            _unserved[hash].push_back(name);
        }
        FC_WARN("Included file " << hash << " is missing from the document, for " << name);
    }
    auto prop = dynamic_cast<Property*>(&referrer);
    auto owner = prop ? Base::freecad_dynamic_cast<DocumentObject>(prop->getContainer()) : nullptr;
    if (owner && owner->getDocument()) {
        owner->getDocument()->tellLost(owner);
    }
}

void BlobReferrerProperty::blobNotThere(const Base::LostDocFile& file)
{
    if (auto prop = dynamic_cast<Property*>(this)) {
        prop->docFileNotThere(file);
    }
}

Base::LostDocFile FileBlobManager::lostFile(const std::string& hash) const
{
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _unread.find(hash);
    if (it != _unread.end()) {
        return Base::LostDocFile(hash, it->second.stored);
    }
    Base::LostDocFile file(hash);
    // It may be there: nobody could look
    file.unreadable = isOriginalHeld();
    return file;
}

void FileBlobManager::unreadRestored(const std::string& name, const std::string& hash,
                                     std::shared_ptr<const Base::StoredEntry> stored)
{
    std::lock_guard<std::mutex> guard(_mutex);
    auto& file = _unread[hash];
    file.name = name;
    file.stored = std::move(stored);
}

bool FileBlobManager::decodeEntry(const Base::StoredEntry& entry, std::string& bytes)
{
    BlobRawMember member;
    member.method = entry.method;
    member.crc = entry.crc;
    member.size = entry.size;
    member.data = entry.data;
    return decodeMember(member, bytes)
        && entry.crc
            == static_cast<std::uint32_t>(
                   crc32_z(0, reinterpret_cast<const Bytef*>(bytes.data()), bytes.size()));
}

FileBlobHandle FileBlobManager::contentNamed(const std::string& hash,
                                             std::shared_ptr<const Base::StoredEntry>& unread)
{
    auto blob = find(hash);
    if (!blob && _source) {
        blob = _source(hash);
    }
    if (!blob) {
        readUntold();
        blob = untold(hash);
    }
    if (!blob) {
        unread = lostFile(hash).stored;
        noteLost(hash);
    }
    return blob;
}

std::vector<std::pair<FileBlobHandle, std::string>>
FileBlobManager::contentsOf(const std::string& folder, long id)
{
    std::vector<std::pair<FileBlobHandle, std::string>> found;
    const std::string mark = std::to_string(id) + ":";
    for (const auto& file : readIndex(folder + "/" + archivePrefix() + indexName())) {
        for (const auto& referrer : file.second.referrers) {
            if (referrer.compare(0, mark.size(), mark) != 0) {
                continue;
            }
            std::shared_ptr<const Base::StoredEntry> unread;
            if (auto blob = contentNamed(file.second.hash, unread)) {
                found.emplace_back(std::move(blob), referrer.substr(mark.size()));
            }
        }
    }
    return found;
}

std::shared_ptr<const Base::StoredEntry>
FileBlobManager::storedEntry(const FileBlobHandle& blob) const
{
    if (!blob) {
        return {};
    }
    auto entry = std::make_shared<Base::StoredEntry>();
    if (blob->inPack()) {
        if (auto member = readMember(*blob)) {
            entry->method = member->method;
            entry->crc = member->crc;
            entry->size = member->size;
            entry->data = member->data;
            return entry;
        }
    }
    if (!blob->read(entry->data)) {
        return {};
    }
    entry->size = entry->data.size();
    entry->crc = static_cast<uint32_t>(
        crc32_z(0, reinterpret_cast<const Bytef*>(entry->data.data()), entry->data.size()));
    return entry;
}

std::string FileBlobManager::hashOfLostFile(const std::string& name)
{
    const std::string stem = name.substr(0, name.find('.'));
    return stem.size() == 40 && stem.find_first_not_of("0123456789abcdef") == std::string::npos
        ? stem : std::string();
}

void FileBlobManager::noteUnread(const std::string& hash,
                                 std::shared_ptr<const Base::StoredEntry> stored,
                                 const BlobReferrer& referrer)
{
    if (!stored || BlobRecorder::current() || !stored->fetch()) {
        return;
    }
    std::lock_guard<std::mutex> guard(_mutex);
    auto& file = _saveUnread[hash];
    if (file.name.empty()) {
        auto unread = _unread.find(hash);
        auto restored = _restoreNames.find(hash);
        file.name = unread != _unread.end() ? unread->second.name
            : restored != _restoreNames.end() ? restored->second : hash + ".brp";
    }
    file.stored = std::move(stored);
    if (!referrer.name.empty()) {
        file.referrers.push_back(std::to_string(referrer.id) + ":" + referrer.name);
    }
}

void FileBlobManager::noteUnread(const std::string& hash, const BlobReferrer& referrer)
{
    noteUnread(hash, lostFile(hash).stored, referrer);
}

void FileBlobManager::setSource(std::function<FileBlobHandle(const std::string&)> source)
{
    _source = std::move(source);
}

std::map<std::string, std::vector<std::string>> FileBlobManager::takeUnserved()
{
    std::lock_guard<std::mutex> guard(_mutex);
    return std::exchange(_unserved, {});
}

void FileBlobManager::noteRestored(BlobReferrerProperty* referrer, const FileBlobHandle& blob)
{
    auto prop = dynamic_cast<Property*>(referrer);
    if (auto obj = Base::freecad_dynamic_cast<DocumentObject>(prop ? prop->getContainer()
                                                                   : nullptr)) {
        std::string name = obj->getNameInDocument() ? obj->getNameInDocument() : "";
        name += '.';
        name += prop->getName() ? prop->getName() : "";
        std::lock_guard<std::mutex> guard(_mutex);
        _restoredRefs[obj->getID()].push_back(blob->hash() + " " + name);
    }
}

void FileBlobManager::addPendingReferrer(const std::string& hash, BlobReferrerProperty* prop)
{
    if (hash.empty() || !prop) {
        return;
    }
    // Content read earlier in this restore, or left over from one before it,
    // can be handed over at once. Everything else waits for the drain.
    // The log a version is read from has it now or never: a value read from
    // an entry of its own asks after the drain
    auto blob = find(hash);
    if (!blob && _source) {
        blob = _source(hash);
    }
    if (!blob) {
        blob = fromOriginal(hash);
    }
    if (!blob && _restoreClosed && !readUntold()) {
        blob = untold(hash);
    }
    else if (!blob && _restoreClosed) {
        blob = find(hash);
    }
    if (blob) {
        if (_restoreClosed && !CrashRecovery::running() && !blob->holds()) {
            // Not the document being read in: a value out of its log, an older
            // one, whose file another program changed (sec 38.24 of
            // docs/TransactionLogJournal.md)
            if (sayOnce("before " + blob->_path + " " + hash)) {
                FC_WARN(changedText(*blob, true));
            }
            return;
        }
        FC_TRACE("referrer served at once from " << hash);
        prop->assignRestoredBlob(blob);
        noteRestored(prop, blob);
        return;
    }
    FC_TRACE("referrer queued for " << hash);
    std::unique_lock<std::mutex> guard(_mutex);
    if (_restoreClosed) {
        // Nothing will dispatch this: the hold is gone and dispatchPending()
        // has already run for the last time. A tier restoring this late has
        // to be restored inside the load instead -- Gui::Document does that
        // for a view provider whose record names a blob. Queuing it would
        // leave the property empty without a word, which is how this went
        // unnoticed once already.
        FC_WARN("Included file " << hash << " requested after the restore closed");
        _unserved[hash].push_back(nameOfReferrer(prop));
        guard.unlock();
        noteLost(hash);
        prop->blobNotThere(lostFile(hash));
        return;
    }
    _pending.emplace_back(hash, prop);
}

void FileBlobManager::removePendingReferrer(BlobReferrerProperty* prop)
{
    std::lock_guard<std::mutex> guard(_mutex);
    _pending.erase(std::remove_if(_pending.begin(), _pending.end(),
                                  [prop](const auto& entry) { return entry.second == prop; }),
                   _pending.end());
}

namespace
{
/** The content of \a hash as another open document's store holds it,
 * imported into \a manager's (blobs do not migrate, their content does).
 *
 * An object copied from one open document into another names what its
 * source holds: a binder's copy on change in a document of its own, whose
 * stream carries no file a library material card reads -- each copy of
 * scanner.FCStd said four of them were missing (docs/HandsOnQueue.md entry
 * 166).
 */
FileBlobHandle fromOpenDocuments(FileBlobManager& manager, const std::string& hash,
                                 std::string& source)
{
    for (auto doc : GetApplication().getDocuments()) {
        auto& other = doc->getFileBlobManager();
        if (&other == &manager) {
            continue;
        }
        if (auto blob = other.find(hash)) {
            std::string bytes;
            if (!blob->read(bytes)) {
                continue;
            }
            const std::string ext = blob->extension();
            auto mine = manager.adoptBytes(bytes, ext.c_str());
            if (mine && mine->hash() == hash) {
                source = doc->getName();
                return mine;
            }
        }
    }
    return {};
}
}  // namespace

void FileBlobManager::dispatchPending()
{
    std::vector<std::pair<std::string, BlobReferrerProperty*>> pending;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        pending.swap(_pending);
    }
    // One absent blob is one defect in the document however many properties
    // name it, so it is counted rather than warned about per referrer. A
    // stock material card is the case that matters: it is deliberately not
    // written (docs/MaterialStorage.md sec 5), so if the installed library
    // can no longer produce its content every object sharing it lands here
    // at once -- 13642 of them in one IFC building, which is 13642 Console
    // dispatches into the report view saying the same sentence.
    // The archive is drained, so a blob still not found is not late, it is
    // absent -- which is what blobUnavailable() tells the property, and its
    // chance to stand in for the content rather than lose the value.
    std::map<std::string, std::pair<std::size_t, std::size_t>> missing;
    // Once, not for each value there is
    const bool told = readUntold();
    for (const auto& entry : pending) {
        auto blob = find(entry.first);
        if (!blob && !told) {
            blob = untold(entry.first);
        }
        if (!blob) {
            // A safety net, not the way a copy should get its files: the
            // reporter, "Keep as safe net, but print warning"
            // (docs/HandsOnQueue.md entry 166). Said, so a copy that left a
            // file behind is not hidden.
            std::string source;
            blob = fromOpenDocuments(*this, entry.first, source);
            if (blob) {
                auto prop = dynamic_cast<Property*>(entry.second);
                FC_WARN("Included file " << entry.first << " was missing from the document; "
                        << "taken from open document '" << source << "' for "
                        << (prop ? prop->getFullName() : std::string("a property")));
            }
        }
        if (blob) {
            entry.second->assignRestoredBlob(blob);
            noteRestored(entry.second, blob);
        }
        else {
            auto& counts = missing[entry.first];
            ++counts.first;
            if (entry.second->blobUnavailable()) {
                ++counts.second;
            }
            else if (!dynamic_cast<PropertyHistory*>(entry.second)) {
                noteLost(entry.first);
                entry.second->blobNotThere(lostFile(entry.first));
                // Not the property that is the file's history, which a copy is
                // without: nothing is made from it. By its type, whatever its
                // name or size
                std::lock_guard<std::mutex> guard(_mutex);
                _unserved[entry.first].push_back(nameOfReferrer(entry.second));
            }
        }
    }
    for (const auto& entry : missing) {
        const auto total = entry.second.first;
        const auto stood_in = entry.second.second;
        std::ostringstream str;
        str << "Included file " << entry.first
            << (lostFile(entry.first).unreadable ? " cannot be read"
                                                 : " is missing from the document");
        if (total > 1) {
            str << ", named by " << total << " properties";
        }
        if (stood_in == total) {
            str << (total > 1 ? "; all of them stood in for it" : "; it was stood in for");
        }
        else if (stood_in) {
            str << "; " << stood_in << " of them stood in for it";
        }
        FC_WARN(str.str());
    }
}

void FileBlobManager::endRestore(bool keepUnclaimed)
{
    {
        std::unordered_map<std::string, FileBlobHandle> hold;
        {
            std::lock_guard<std::mutex> guard(_mutex);
            _pending.clear();
            hold.swap(_restoreHold);
            if (keepUnclaimed) {
                for (const auto& kv : hold) {
                    _keptUnclaimed[kv.first] = kv.second;
                }
            }
            _restoreNames.clear();
            // From here a referrer arriving is a bug in whatever produced it,
            // not something to wait for; addPendingReferrer() says so out loud.
            _restoreClosed = true;
        }
        // Released outside the lock: the last reference to unclaimed content
        // dies here, and ~FileBlob calls back into release().
    }
    // Content a forward-only read handed over entry by entry is still in
    // memory; the restore is its batch.
    try {
        flush();
    }
    catch (const Base::Exception& e) {
        FC_ERR("Blob store: " << e.what());
    }
}

std::string FileBlobManager::blobDir() const
{
    const std::string root = transientPath() + "/blobs";
    Base::FileInfo(root).createDirectory();
    return root;
}

std::string FileBlobManager::newBlobPath(const char* extension) const
{
    // A uuid, not the content hash: at insertFile() time there may be no
    // referrer to name the file after, the store is a cache nothing outside
    // may address by path, and a stored file is read-only and held by
    // absolute path -- so renaming one mid-session would be churn for
    // nothing. The extension is kept in the name because the path is handed
    // to whatever consumes the content -- but not as the name's last one:
    // every file here ends in ".blob" (neutralSuffix, docs/HandsOnQueue.md
    // entry 206), so that the close that deletes the directory deletes no
    // ".png" for a ransomware heuristic to guard. The consumers read the
    // type through storedExtension() or the blob, not off the path.
    const std::string dir = blobDir();
    // Whatever the caller passed, it becomes part of a path here, and the
    // callers upstream of this take it from a name that came from Python.
    std::string ext = extension ? extension : "";
    if (!ext.empty() && ext[0] == '.') {
        ext.erase(ext.begin());
    }
    ext = isPlainExtension(ext) ? "." + ext : std::string();
    Base::FileInfo fi;
    do {
        Base::Uuid uuid;
        fi.setFile(dir + "/" + uuid.getValue() + ext + neutralSuffix());
    } while (fi.exists());
    return fi.filePath();
}

std::string FileBlobManager::neutralName(const std::string& name)
{
    return name + neutralSuffix();
}

std::string FileBlobManager::storedExtension(const std::string& path)
{
    const std::string suffix = neutralSuffix();
    std::string stem = path;
    if (stem.size() > suffix.size()
            && stem.compare(stem.size() - suffix.size(), suffix.size(), suffix) == 0) {
        stem.erase(stem.size() - suffix.size());
    }
    return Base::FileInfo(stem).extension();
}

std::string FileBlobManager::uniquePath(const std::string& name) const
{
    const std::string dir = transientPath();
    // The name may be a file's, one opened: no path is taken from it
    // (register 968)
    std::string plain = name.substr(name.find_last_of("/\\") + 1);
    if (!Base::isInnerNameEverywhere(plain))
        plain = "file";
    Base::FileInfo fi(dir + "/" + plain);
    while (fi.exists()) {
        Base::Uuid uuid;
        fi.setFile(dir + "/" + plain + "." + uuid.getValue());
    }
    return fi.filePath();
}

FileBlobHandle FileBlobManager::make(const std::string& hash, const std::string& path,
                                     uint64_t size)
{
    // Not shared_ptr's make_shared: the constructor is private to keep blobs
    // creatable only through the manager that owns their lifetime.
    std::shared_ptr<FileBlob> blob(new FileBlob());
    blob->_owner = this;
    blob->_hash = hash;
    blob->_path = path;
    blob->_size = size;
    // The type is the blob's own record from here on: the path's last
    // extension is the neutral suffix (entry 206), and an old-style path
    // without it still answers with its extension
    if (!path.empty()) {
        blob->_ext = storedExtension(path);
    }
    _blobs[hash] = blob;
    return blob;
}

FileBlobHandle FileBlobManager::find(const std::string& hash) const
{
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _blobs.find(hash);
    if (it == _blobs.end()) {
        return {};
    }
    return it->second.lock();
}

namespace
{
/// An extension as a blob keeps it: no dot, and only a plain one.
std::string plainExtension(const char* extension)
{
    std::string ext = extension ? extension : "";
    if (!ext.empty() && ext[0] == '.') {
        ext.erase(ext.begin());
    }
    return isPlainExtension(ext) ? ext : std::string();
}

bool readWholeFile(const Base::FileInfo& fi, std::string& bytes)
{
    Base::ifstream from(fi, std::ios::in | std::ios::binary);
    if (!from) {
        return false;
    }
    std::ostringstream buffer;
    buffer << from.rdbuf();
    bytes = buffer.str();
    return true;
}
}  // namespace

FileBlobHandle FileBlobManager::insertFile(const char* srcPath, const char* extension)
{
    Base::FileInfo src(srcPath);
    if (!src.exists()) {
        std::stringstream str;
        str << "FileBlobManager: file " << srcPath << " does not exist.";
        THROWM(Base::FileSystemError, str.str())
    }

    // The name the referrer will store this under decides the extension when
    // there is one: the source is often a scratch file whose name says less
    // about the content than the name the property gives it.
    std::string ext = extension ? extension : storedExtension(src.filePath());
    if (!ext.empty() && ext[0] != '.') {
        ext.insert(ext.begin(), '.');
    }

    // Into the pack store without a file: a consumer that wants one asks
    // for its path.
    if (packStore() && src.size() <= memberCap()) {
        std::string bytes;
        if (!readWholeFile(src, bytes)) {
            std::stringstream str;
            str << "FileBlobManager: cannot read " << srcPath;
            THROWM(Base::FileSystemError, str.str())
        }
        return adoptBytes(bytes, ext.c_str());
    }

    const std::string hash = hashFile(srcPath);
    if (hash.empty()) {
        std::stringstream str;
        str << "FileBlobManager: cannot read " << srcPath << " to hash it.";
        THROWM(Base::FileSystemError, str.str())
    }

    if (auto existing = find(hash)) {
        // Content already stored: share it, whatever the caller calls it.
        if (existing->inPlace() && (existing->_untold || !existing->holds())) {
            std::string bytes;
            if (readWholeFile(src, bytes)) {
                return whole(std::move(existing), bytes, ext);
            }
        }
        return existing;
    }
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _blobs.find(hash);
    if (it != _blobs.end()) {
        if (auto existing = it->second.lock()) {
            return existing;
        }
    }

    const std::string dst = newBlobPath(ext.empty() ? nullptr : ext.c_str());
    if (!src.copyTo(dst.c_str())) {
        std::stringstream str;
        str << "FileBlobManager: cannot copy " << srcPath << " to " << dst;
        THROWM(Base::FileSystemError, str.str())
    }

    // Blobs are immutable; read-only makes accidental in-place edits fail loudly
    // instead of silently changing every referrer's content.
    Base::FileInfo fi(dst);
    fi.setPermissions(Base::FileInfo::ReadOnly);

    return make(hash, dst, fileSize(dst.c_str()));
}

FileBlobHandle FileBlobManager::adoptFile(const char* path, const char* extension)
{
    Base::FileInfo fi(path);
    if (!fi.exists()) {
        std::stringstream str;
        str << "FileBlobManager: cannot adopt missing file " << path;
        THROWM(Base::FileSystemError, str.str())
    }

    // A scratch file is named after what it holds, so its own extension is
    // the right one to keep; a staging path is not, and its caller passes
    // what it knows instead -- which may be nothing, and an empty extension
    // says exactly that.
    std::string ext = extension ? extension : storedExtension(fi.filePath());
    if (!ext.empty() && ext[0] != '.') {
        ext.insert(ext.begin(), '.');
    }

    if (packStore() && fi.size() <= memberCap()) {
        // Into the pack store, so a save copies it compressed; and the file,
        // which exists already, becomes the blob's own -- a caller adopting
        // one usually wants a path next, and writing it again would cost the
        // create the store saves everywhere else.
        std::string bytes;
        if (!readWholeFile(fi, bytes)) {
            std::stringstream str;
            str << "FileBlobManager: cannot read " << path;
            THROWM(Base::FileSystemError, str.str())
        }
        FileBlobHandle blob = adoptBytes(bytes, ext.c_str());
        std::lock_guard<std::mutex> once(_materializeMutex);
        if (!blob->inArchive()) {
            if (blob->_path != fi.filePath()) {
                fi.setPermissions(Base::FileInfo::ReadWrite);
                fi.deleteFile();
            }
            return blob;
        }
        const std::string dst = newBlobPath(ext.empty() ? nullptr : ext.c_str());
        fi.setPermissions(Base::FileInfo::ReadWrite);
        if (fi.renameFile(dst.c_str())) {
            Base::FileInfo(dst).setPermissions(Base::FileInfo::ReadOnly);
            {
                std::lock_guard<std::mutex> guard(_mutex);
                blob->_path = dst;
            }
            blob->_materialized.store(true, std::memory_order_release);
        }
        else {
            fi.deleteFile();
        }
        return blob;
    }

    const std::string hash = hashFile(path);
    if (hash.empty()) {
        std::stringstream str;
        str << "FileBlobManager: cannot read " << path << " to hash it.";
        THROWM(Base::FileSystemError, str.str())
    }

    if (auto existing = find(hash);
        existing && existing->inPlace() && (existing->_untold || !existing->holds())) {
        std::string bytes;
        if (readWholeFile(fi, bytes)) {
            whole(std::move(existing), bytes, ext);
        }
    }
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _blobs.find(hash);
    if (it != _blobs.end()) {
        if (auto existing = it->second.lock()) {
            // Content already stored: drop the incoming duplicate. _path and
            // not path(), which for a packed blob writes its file and takes
            // this same lock to do it.
            if (existing->_path != fi.filePath()) {
                fi.setPermissions(Base::FileInfo::ReadWrite);
                fi.deleteFile();
            }
            return existing;
        }
    }

    // Move it into the store.
    const std::string dst = newBlobPath(ext.empty() ? nullptr : ext.c_str());
    if (fi.filePath() != dst) {
        fi.setPermissions(Base::FileInfo::ReadWrite);
        if (!fi.renameFile(dst.c_str())) {
            std::stringstream str;
            str << "FileBlobManager: cannot rename " << fi.filePath() << " to " << dst;
            THROWM(Base::FileSystemError, str.str())
        }
        fi.setFile(dst);
    }

    fi.setPermissions(Base::FileInfo::ReadOnly);
    return make(hash, fi.filePath(), fileSize(fi.filePath().c_str()));
}

FileBlobHandle FileBlobManager::adoptBytes(const std::string& bytes, const char* extension)
{
    return adoptMember(hashBytes(bytes), bytes, nullptr, extension);
}

FileBlobHandle FileBlobManager::holdBytes(const std::string& bytes, const char* extension)
{
    const std::string hash = hashBytes(bytes);
    const std::string ext = plainExtension(extension);
    auto member = encodeMember(bytes, hash + (ext.empty() ? "" : "." + ext), deflates());
    if (!mayHold(member->data.size()))
        THROWM(Base::FileSystemError, "there is no room for it in the temporary folder, and it is "
                                      "too large to be held in memory")
    return adoptMember(hash, bytes, std::move(member), extension, true);
}

bool FileBlobManager::mayHold(std::size_t size) const
{
    // Compressed, in all: an 8 GB machine has it to spare, and a history of
    // more than this has gigabytes to go through
    uint64_t cap = 256u * 1024u * 1024u;
    if (const char* env = std::getenv("FC_BLOB_HOLD_KB"))
        cap = std::strtoull(env, nullptr, 10) * 1024u;
    std::lock_guard<std::mutex> guard(_mutex);
    return _unflushedBytes + size <= cap;
}

FileBlobHandle FileBlobManager::adoptMember(const std::string& hash,
                                            const std::string& bytes,
                                            std::shared_ptr<BlobRawMember> member,
                                            const char* extension,
                                            bool inMemory)
{
    const std::string ext = plainExtension(extension);
    const bool pack = inMemory || (packStore() && bytes.size() <= memberCap());

    // What the store has already costs nothing: a live blob is shared, and
    // content still on disk or in memory from an earlier life is taken back
    // without writing it again -- a shape changed and changed back, or an
    // undo reaching past the content's release.
    auto known = [&]() -> FileBlobHandle {
        auto it = _blobs.find(hash);
        if (it != _blobs.end()) {
            if (auto existing = it->second.lock()) {
                return existing;
            }
        }
        auto on = _where.find(hash);
        if (on != _where.end()) {
            return makePacked(hash, bytes.size(), ext, nullptr, on->second);
        }
        auto held = _unflushed.find(hash);
        if (held != _unflushed.end()) {
            return makePacked(hash, bytes.size(), ext, held->second, 0);
        }
        return {};
    };

    // One that lives may be a file another program changed since: these are the
    // bytes it is to have (whole())
    FileBlobHandle live;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        live = known();
        if (!live && !pack) {
            // Written straight to its place in the store: there is nothing to
            // adopt from, so there is no staging path to move and no reason to
            // hash a file that was just written from bytes already hashed here.
            return make(hash, writeNewFile(bytes, ext.c_str()), bytes.size());
        }
    }
    if (live) {
        return whole(std::move(live), bytes, ext);
    }
    // Compressed outside the lock, once in the content's life (sec 15.7).
    if (!member) {
        member = encodeMember(bytes, hash + (ext.empty() ? "" : "." + ext), deflates());
    }
    FileBlobHandle blob;
    bool full = false;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        blob = known();
        if (!blob) {
            blob = makePacked(hash, bytes.size(), ext, std::move(member), 0);
        }
        full = !inMemory && _unflushedBytes >= segmentCap();
    }
    if (full) {
        // A segment's worth gathered: that is a batch too.
        try {
            flush();
        }
        catch (const Base::Exception& e) {
            FC_ERR("Blob store: " << e.what());
        }
    }
    return whole(std::move(blob), bytes);
}

std::string FileBlobManager::writeNewFile(const std::string& bytes, const char* extension) const
{
    const std::string dst = newBlobPath(extension && *extension ? extension : nullptr);
    // For the tests, where the system has no limit to set on a file's size
    if (std::getenv("FC_BLOB_WRITE_FAILS"))
        THROWM(Base::FileSystemError, "told to fail (FC_BLOB_WRITE_FAILS)")
    {
        Base::ofstream to(Base::FileInfo(dst), std::ios::out | std::ios::binary | std::ios::trunc);
        if (!to) {
            std::stringstream str;
            str << "FileBlobManager: cannot create " << dst;
            THROWM(Base::FileSystemError, str.str())
        }
        if (!bytes.empty()) {
            to.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        }
        // The last of it leaves the buffer here: a file cut off for no room
        // would be taken for the content it is named by (register 1008)
        to.close();
        if (!to) {
            Base::FileInfo(dst).deleteFile();
            std::stringstream str;
            str << "FileBlobManager: cannot write " << dst;
            THROWM(Base::FileSystemError, str.str())
        }
    }

    Base::FileInfo fi(dst);
    fi.setPermissions(Base::FileInfo::ReadOnly);
    return fi.filePath();
}

void FileBlobManager::materialize(const FileBlob& blob)
{
    // Its own lock, so two threads asking for the same path write one file;
    // not the store's, which reading the content takes.
    std::lock_guard<std::mutex> once(_materializeMutex);
    if (!blob.inArchive()) {
        return;
    }
    std::string bytes;
    if (!readPacked(blob, bytes)) {
        FC_ERR("Included file " << blob._hash << " cannot be read back out of the blob store");
        return;
    }
    std::string path;
    try {
        path = writeNewFile(bytes, blob._ext.c_str());
    }
    catch (const Base::Exception& e) {
        FC_ERR("Included file " << blob._hash << ": " << e.what());
        return;
    }
    {
        std::lock_guard<std::mutex> guard(_mutex);
        blob._path = path;
    }
    blob._materialized.store(true, std::memory_order_release);
}

std::vector<FileBlobHandle> FileBlobManager::blobs() const
{
    std::lock_guard<std::mutex> guard(_mutex);
    std::vector<FileBlobHandle> result;
    result.reserve(_blobs.size());
    for (const auto& entry : _blobs) {
        if (auto blob = entry.second.lock()) {
            result.push_back(std::move(blob));
        }
    }
    return result;
}

void FileBlobManager::release(FileBlob* blob)
{
    std::lock_guard<std::mutex> guard(_mutex);

    auto it = _blobs.find(blob->_hash);
    if (it != _blobs.end()) {
        if (auto live = it->second.lock()) {
            // A replacement blob already owns this key, and therefore this
            // path -- deleting the file would destroy its content. Note that
            // a weak_ptr reports expired as soon as the use count hits zero,
            // which is before ~FileBlob runs, so this is reachable.
            if (live.get() != blob) {
                return;
            }
        }
        else {
            _blobs.erase(it);
        }
    }

    // Content that died before a batch wrote it never reaches the disk;
    // content in a segment is dead space the worker may reclaim.
    if (blob->_packed && blob->_segment == 0) {
        auto held = _unflushed.find(blob->_hash);
        if (held != _unflushed.end()) {
            _unflushedBytes -= held->second->data.size();
            _unflushed.erase(held);
        }
    }
    else if (blob->_packed) {
        scheduleMaintenance();
    }

    // The document's folder's file, read where it is (sec 38.9): never ours
    // to delete.
    if (blob->_path.empty() || blob->_inPlace.load(std::memory_order_acquire)) {
        return;
    }
    Base::FileInfo fi(blob->_path);
    if (fi.exists()) {
        fi.setPermissions(Base::FileInfo::ReadWrite);
        fi.deleteFile();
    }
}

// ---------------------------------------------------------------------------
// The pack store (docs/FileBlobsManager.md sec 15.7-15.10)
// ---------------------------------------------------------------------------

/** One segment: a zip file `seg-<N>.<g>` in the blob directory.
 *
 * Its members are named by content hash, so its central directory is the
 * index (sec 15.8), read into byHash when a generation is installed. A
 * generation is immutable once named; the next one replaces it whole.
 */
struct FileBlobManager::Segment
{
    int number {0};
    int generation {0};
    std::shared_ptr<BlobArchive> file;
    /// hash -> entry index in file
    std::unordered_map<std::string, std::size_t> byHash;
};

bool FileBlobManager::packStore() const
{
    return _history && DocumentParams::getArchiveBlobStore();
}

uint64_t FileBlobManager::segmentCap() const
{
    return static_cast<uint64_t>(std::max<long>(DocumentParams::getBlobSegmentSize(), 4)) * 1024u;
}

uint64_t FileBlobManager::appendCap() const
{
    const uint64_t append =
        static_cast<uint64_t>(std::max<long>(DocumentParams::getBlobAppendSize(), 4)) * 1024u;
    return std::min(append, segmentCap());
}

uint64_t FileBlobManager::memberCap() const
{
    return segmentCap() / 4;
}

FileBlobHandle FileBlobManager::makePacked(const std::string& hash,
                                           uint64_t size,
                                           const std::string& ext,
                                           std::shared_ptr<const BlobRawMember> member,
                                           int segment)
{
    FileBlobHandle blob = make(hash, std::string(), size);
    blob->_ext = ext;
    blob->_packed = true;
    blob->_segment = segment;
    blob->_materialized.store(false, std::memory_order_release);
    if (segment == 0 && member)
        noteUnflushed(hash, std::move(member));
    return blob;
}

void FileBlobManager::noteUnflushed(const std::string& hash,
                                    std::shared_ptr<const BlobRawMember> member)
{
    if (!_unflushed.count(hash)) {
        _unflushedBytes += member->data.size();
        _unflushed.emplace(hash, std::move(member));
    }
}

int FileBlobManager::resolveSegment(int number) const
{
    for (auto it = _redirect.find(number); it != _redirect.end(); it = _redirect.find(number)) {
        number = it->second;
    }
    return number;
}

bool FileBlobManager::isLive(const std::string& hash) const
{
    auto it = _blobs.find(hash);
    return it != _blobs.end() && !it->second.expired();
}

int FileBlobManager::newSegmentNumber()
{
    if (_nextSegment == 0) {
        // Numbers are never reused in a store (sec 15.10), and a directory
        // may hold segments this manager did not write.
        int highest = 0;
        QDir dir(QString::fromUtf8(blobDir().c_str()));
        for (const QString& name : dir.entryList({QStringLiteral("seg-*")}, QDir::Files)) {
            const QString number = name.mid(4).section(QLatin1Char('.'), 0, 0);
            highest = std::max(highest, number.toInt());
        }
        _nextSegment = highest + 1;
    }
    return _nextSegment++;
}

std::shared_ptr<const BlobRawMember> FileBlobManager::readMember(const FileBlob& blob) const
{
    for (int attempt = 0; attempt < 2; ++attempt) {
        std::shared_ptr<BlobArchive> file;
        std::size_t index = 0;
        {
            std::lock_guard<std::mutex> guard(_mutex);
            if (!blob._packed) {
                return {};
            }
            if (blob._segment == 0) {
                auto held = _unflushed.find(blob._hash);
                return held != _unflushed.end() ? held->second : nullptr;
            }
            auto seg = _segments.find(resolveSegment(blob._segment));
            if (seg == _segments.end()) {
                return {};
            }
            auto hit = seg->second->byHash.find(blob._hash);
            if (hit == seg->second->byHash.end()) {
                return {};
            }
            file = seg->second->file;
            index = hit->second;
        }
        // Read with no lock held: the generation is immutable, and a rewrite
        // that retires it meanwhile leaves this reader its file (sec 15.7).
        auto member = std::make_shared<BlobRawMember>();
        if (file->readRaw(index, *member)) {
            return member;
        }
        // The transient directory may have moved under the segment.
        if (attempt == 0 && !Base::FileInfo(file->path()).exists()) {
            const_cast<FileBlobManager*>(this)->relocate();
            continue;
        }
        break;
    }
    return {};
}

bool FileBlobManager::readPacked(const FileBlob& blob, std::string& bytes) const
{
    auto member = readMember(blob);
    return member && decodeMember(*member, bytes);
}

void FileBlobManager::writeGeneration(int number,
                                      const std::vector<std::pair<int, std::string>>& copies,
                                      const std::vector<std::shared_ptr<const BlobRawMember>>& added)
{
    // The sources as they are now. Only a writer changes them, and the
    // caller holds _writeMutex.
    std::map<int, std::shared_ptr<Segment>> sources;
    int generation = 1;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        for (const auto& copy : copies) {
            auto it = _segments.find(copy.first);
            if (it != _segments.end()) {
                sources.emplace(copy.first, it->second);
            }
        }
        auto own = _segments.find(number);
        if (own != _segments.end()) {
            sources.emplace(number, own->second);
            generation = own->second->generation + 1;
        }
    }

    // Written straight to its name, never renamed into place (sec 15.11):
    // on the monitored laptop renaming a zip under about 10 MB costs 3-11 s,
    // and writing the same bytes to their final name costs nothing. The
    // name is new -- a generation is never reused -- so a rename bought no
    // atomicity: no reader opens a generation before it is installed below,
    // which is after the file is complete and flushed. A crash mid-write
    // leaves a file whose central directory does not check out, which is
    // debris as a `.tmp` was.
    const std::string path =
        blobDir() + "/seg-" + std::to_string(number) + "." + std::to_string(generation);
    {
        SegmentWriter out(path);
        BlobRawMember member;
        for (const auto& copy : copies) {
            auto seg = sources.find(copy.first);
            if (seg == sources.end()) {
                continue;
            }
            auto hit = seg->second->byHash.find(copy.second);
            // Copied raw, never decoded or compressed again.
            if (hit == seg->second->byHash.end()
                || !seg->second->file->readRaw(hit->second, member)) {
                FC_ERR("Blob store: member " << copy.second << " cannot be read out of "
                                             << seg->second->file->path());
                continue;
            }
            out.add(member);
        }
        for (const auto& add : added) {
            out.add(*add);
        }
        if (!out.finish()) {
            THROWM(Base::FileSystemError, "Blob store: cannot write " + path)
        }
    }
    syncDirectoryOf(path);
    auto file = std::make_shared<BlobArchive>(path, true);
    auto segment = std::make_shared<Segment>();
    segment->number = number;
    segment->generation = generation;
    segment->file = file;
    for (std::size_t i = 0; i < file->entries().size(); ++i) {
        segment->byHash.emplace(memberHash(file->entries()[i].name), i);
    }
    file->close();

    // Strong references taken below die after the lock is let go: ~FileBlob
    // takes it.
    std::vector<FileBlobHandle> holding;
    // Content taken back to memory: live again after the rewrite was planned
    // without it.
    std::vector<std::pair<std::string, std::shared_ptr<BlobRawMember>>> rescued;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        for (const auto& add : added) {
            const std::string hash = memberHash(add->name);
            _where[hash] = number;
            auto held = _unflushed.find(hash);
            if (held != _unflushed.end() && held->second == add) {
                _unflushedBytes -= add->data.size();
                _unflushed.erase(held);
            }
            auto it = _blobs.find(hash);
            if (it != _blobs.end()) {
                if (auto blob = it->second.lock()) {
                    if (blob->_packed && blob->_segment == 0) {
                        blob->_segment = number;
                    }
                    holding.push_back(std::move(blob));
                }
            }
        }
        for (const auto& source : sources) {
            for (const auto& member : source.second->byHash) {
                const std::string& hash = member.first;
                if (segment->byHash.count(hash)) {
                    _where[hash] = number;
                    continue;
                }
                auto on = _where.find(hash);
                if (on == _where.end() || on->second != source.first) {
                    continue;
                }
                _where.erase(on);
                auto it = _blobs.find(hash);
                FileBlobHandle blob = it != _blobs.end() ? it->second.lock() : nullptr;
                if (!blob || !blob->_packed || resolveSegment(blob->_segment) != source.first) {
                    continue;
                }
                // Taken back after the plan was made: back to memory, for
                // the next batch.
                auto copy = std::make_shared<BlobRawMember>();
                if (source.second->file->readRaw(member.second, *copy)) {
                    blob->_segment = 0;
                    _unflushedBytes += copy->data.size();
                    _unflushed[hash] = copy;
                }
                holding.push_back(std::move(blob));
            }
        }
        for (const auto& source : sources) {
            if (source.first != number) {
                // Merged: the handles naming it now read the new segment.
                _segments.erase(source.first);
                _redirect[source.first] = number;
                if (_appendSegment == source.first) {
                    _appendSegment = 0;
                }
            }
        }
        _segments[number] = segment;
        _archives.erase(std::remove_if(_archives.begin(), _archives.end(),
                                       [](const auto& held) { return held.expired(); }),
                        _archives.end());
        _archives.push_back(file);
    }
    // The retired generations go with `sources`, each file deleted when its
    // last reader lets go.
}

void FileBlobManager::flush()
{
    // The batch only: the dead dropped from the segment written to is all
    // the repack a caller's thread pays; the rest is the worker's.
    std::lock_guard<std::mutex> writing(_writeMutex);
    flushLocked();
}

void FileBlobManager::flushLocked()
{
    const uint64_t cap = segmentCap();
    // Adding to a segment rewrites it whole: past this, the batch starts a
    // new one rather than copy the old one's members again (sec 37.4 P8 of
    // docs/TransactionLogJournal.md); maintain() merges the small ones.
    const uint64_t append = appendCap();
    for (;;) {
        std::vector<std::shared_ptr<const BlobRawMember>> batch;
        std::vector<std::pair<int, std::string>> keep;
        int number = 0;
        {
            std::lock_guard<std::mutex> guard(_mutex);
            // Dead before it was written: gone, and never on disk.
            std::vector<std::shared_ptr<const BlobRawMember>> live;
            for (auto it = _unflushed.begin(); it != _unflushed.end();) {
                if (!isLive(it->first)) {
                    _unflushedBytes -= it->second->data.size();
                    it = _unflushed.erase(it);
                    continue;
                }
                live.push_back(it->second);
                ++it;
            }
            if (live.empty()) {
                return;
            }
            // Name order, so the same content makes the same segment.
            std::sort(live.begin(), live.end(), [](const auto& a, const auto& b) {
                return a->name < b->name;
            });

            // The segment being written to, while it has room: its live
            // members carried into the next generation, its dead ones
            // dropped on the way (repack rides the rewrite, sec 15.7).
            uint64_t used = 0;
            auto seg = _segments.find(_appendSegment);
            if (seg != _segments.end()) {
                const auto& entries = seg->second->file->entries();
                for (const auto& member : seg->second->byHash) {
                    auto on = _where.find(member.first);
                    if (isLive(member.first) && on != _where.end() && on->second == _appendSegment) {
                        keep.emplace_back(_appendSegment, member.first);
                        used += entries[member.second].compressedSize;
                    }
                }
                if (used + live.front()->data.size() > append
                    || keep.size() >= segmentMaxMembers) {
                    keep.clear();
                    used = 0;
                    _appendSegment = 0;
                }
            }
            else {
                _appendSegment = 0;
            }
            number = _appendSegment ? _appendSegment : newSegmentNumber();
            for (const auto& member : live) {
                if ((!batch.empty() && used + member->data.size() > cap)
                    || keep.size() + batch.size() >= segmentMaxMembers) {
                    break;
                }
                batch.push_back(member);
                used += member->data.size();
            }
            std::sort(keep.begin(), keep.end());
        }
        writeGeneration(number, keep, batch);
        std::lock_guard<std::mutex> guard(_mutex);
        _appendSegment = number;
    }
}

void FileBlobManager::maintain()
{
    const uint64_t cap = segmentCap();
    struct Plan
    {
        int number {0};
        std::vector<std::pair<int, std::string>> keep;
        uint64_t live {0};
        uint64_t total {0};
    };
    std::vector<Plan> plans;
    int append = 0;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        append = _appendSegment;
        for (const auto& seg : _segments) {
            Plan plan;
            plan.number = seg.first;
            const auto& entries = seg.second->file->entries();
            for (const auto& member : seg.second->byHash) {
                const uint64_t size = entries[member.second].compressedSize;
                plan.total += size;
                auto on = _where.find(member.first);
                if (isLive(member.first) && on != _where.end() && on->second == seg.first) {
                    plan.keep.emplace_back(seg.first, member.first);
                    plan.live += size;
                }
            }
            std::sort(plan.keep.begin(), plan.keep.end());
            plans.push_back(std::move(plan));
        }
    }

    std::vector<Plan*> small;
    for (auto& plan : plans) {
        if (plan.keep.empty()) {
            // Nothing live: deleted, not rewritten.
            std::shared_ptr<Segment> gone;
            std::lock_guard<std::mutex> guard(_mutex);
            auto it = _segments.find(plan.number);
            if (it == _segments.end()) {
                continue;
            }
            // Something taken back since the plan was made keeps it.
            bool taken = false;
            for (const auto& member : it->second->byHash) {
                auto on = _where.find(member.first);
                if (on != _where.end() && on->second == plan.number && isLive(member.first)) {
                    taken = true;
                    break;
                }
            }
            if (taken) {
                continue;
            }
            for (const auto& member : it->second->byHash) {
                auto on = _where.find(member.first);
                if (on != _where.end() && on->second == plan.number) {
                    _where.erase(on);
                }
            }
            gone = std::move(it->second);
            _segments.erase(it);
            if (_appendSegment == plan.number) {
                _appendSegment = 0;
            }
            continue;
        }
        if (plan.number == append) {
            continue;
        }
        // A segment nothing is written to shrinks once half of it is dead.
        if (plan.live * 2 < plan.total) {
            writeGeneration(plan.number, plan.keep, {});
        }
        if (plan.live < cap / 4) {
            small.push_back(&plan);
        }
    }

    // Several small segments are merged into one (sec 15.8): a new number,
    // higher than theirs, and the handles naming them redirected. Like
    // sizes merge, the smallest first: a group goes only when none of it is
    // more than half of it, so a merged segment is not written again for
    // every small one a batch leaves after it (sec 37.4 P8 of
    // docs/TransactionLogJournal.md) -- each byte is merged a logarithmic number of
    // times.
    std::stable_sort(small.begin(), small.end(),
                     [](const Plan* a, const Plan* b) { return a->live < b->live; });
    std::size_t start = 0;
    while (start + 1 < small.size()) {
        std::vector<std::pair<int, std::string>> keep;
        uint64_t live = 0;
        std::size_t end = start;
        // Ascending: the one added last is the largest, at most what the
        // group holds already.
        while (end < small.size() && live + small[end]->live <= cap
               && (end == start || small[end]->live <= live)
               && keep.size() + small[end]->keep.size() < segmentMaxMembers) {
            live += small[end]->live;
            keep.insert(keep.end(), small[end]->keep.begin(), small[end]->keep.end());
            ++end;
        }
        if (end - start >= 2) {
            int number = 0;
            {
                std::lock_guard<std::mutex> guard(_mutex);
                number = newSegmentNumber();
            }
            writeGeneration(number, keep, {});
            start = end;
        }
        else {
            start = std::max(end, start + 1);
        }
    }
}

std::unique_lock<std::mutex> FileBlobManager::holdWrites()
{
    return std::unique_lock<std::mutex>(_writeMutex);
}

void FileBlobManager::shutdown()
{
    stopWorker();
    closeArchives();
}

void FileBlobManager::scheduleMaintenance()
{
    std::lock_guard<std::mutex> guard(_workerMutex);
    if (_workerStop) {
        return;
    }
    _maintenanceDue = true;
    if (!_worker.joinable()) {
        // This is reached from ~FileBlob, which may not throw. A worker
        // that cannot be started -- the process at its limit of threads,
        // or of address space for another stack -- leaves the pass due,
        // for the next call to start it.
        try {
            _worker = std::thread([this]() {
                ParameterWorkerScope scope("FileBlobManager");
                workerLoop();
            });
        }
        catch (const std::system_error& e) {
            static bool told = false;
            if (!told) {
                told = true;
                FC_WARN("Blob store: no thread for its maintenance (" << e.what()
                        << "); it waits for one");
            }
            return;
        }
    }
    _wake.notify_one();
}

void FileBlobManager::workerLoop()
{
    std::unique_lock<std::mutex> lock(_workerMutex);
    for (;;) {
        _wake.wait(lock, [this]() { return _workerStop || _maintenanceDue; });
        // Settle first: deleting a thousand objects is a thousand releases,
        // and one pass after them. A save reading the segments is waited
        // out the same way.
        while (!_workerStop && (_maintenanceDue || _saving.load() > 0)) {
            _maintenanceDue = false;
            _wake.wait_for(lock, std::chrono::milliseconds(200), [this]() { return _workerStop; });
        }
        if (_workerStop) {
            return;
        }
        lock.unlock();
        try {
            std::lock_guard<std::mutex> writing(_writeMutex);
            maintain();
        }
        catch (const Base::Exception& e) {
            FC_ERR("Blob store: " << e.what());
        }
        catch (const std::exception& e) {
            FC_ERR("Blob store: " << e.what());
        }
        lock.lock();
    }
}

void FileBlobManager::stopWorker()
{
    {
        std::lock_guard<std::mutex> guard(_workerMutex);
        _workerStop = true;
    }
    _wake.notify_all();
    if (_worker.joinable() && _worker.get_id() != std::this_thread::get_id()) {
        _worker.join();
    }
}

std::size_t FileBlobManager::recoverStore()
{
    std::lock_guard<std::mutex> writing(_writeMutex);
    const std::string dir = blobDir();
    QDir qdir(QString::fromUtf8(dir.c_str()));
    if (!qdir.exists()) {
        return 0;
    }
    // Segments by number, generations newest first.
    std::map<int, std::vector<int>> generations;
    std::vector<std::string> loose;
    for (const QString& name : qdir.entryList(QDir::Files)) {
        if (name.startsWith(QStringLiteral("seg-"))) {
            bool okNumber = false;
            bool okGeneration = false;
            const int number = name.mid(4).section(QLatin1Char('.'), 0, 0).toInt(&okNumber);
            const int generation = name.section(QLatin1Char('.'), 1, 1).toInt(&okGeneration);
            if (okNumber && okGeneration && number > 0 && generation > 0) {
                generations[number].push_back(generation);
                continue;
            }
            // A name no writer of this store makes: a `.tmp` of an older
            // build, or debris.
            Base::FileInfo(dir + "/" + name.toStdString()).deleteFile();
            continue;
        }
        if (name == QString::fromUtf8(indexName())) {
            continue;
        }
        loose.push_back(dir + "/" + name.toStdString());
    }

    std::size_t found = 0;
    std::vector<std::shared_ptr<Segment>> kept;
    for (auto& entry : generations) {
        auto& gens = entry.second;
        std::sort(gens.rbegin(), gens.rend());
        std::shared_ptr<Segment> segment;
        for (int generation : gens) {
            const std::string path = dir + "/seg-" + std::to_string(entry.first) + "."
                + std::to_string(generation);
            if (segment) {
                // Superseded: a newer generation is complete, and holds every
                // member of this one that was live when it was written.
                Base::FileInfo(path).deleteFile();
                continue;
            }
            try {
                auto file = std::make_shared<BlobArchive>(path, true);
                segment = std::make_shared<Segment>();
                segment->number = entry.first;
                segment->generation = generation;
                segment->file = file;
                for (std::size_t i = 0; i < file->entries().size(); ++i) {
                    segment->byHash.emplace(memberHash(file->entries()[i].name), i);
                }
                file->close();
            }
            catch (const Base::Exception& e) {
                // Cut short by the crash: its directory is not there, or does
                // not check out (sec 15.11). Debris, as a `.tmp` was.
                FC_WARN("Blob store: " << path << " is incomplete, deleted: " << e.what());
                Base::FileInfo(path).deleteFile();
            }
        }
        if (segment) {
            kept.push_back(segment);
        }
    }

    // Hashed outside the lock: loose files are the large ones.
    std::vector<std::pair<std::string, std::pair<std::string, uint64_t>>> hashed;
    for (const auto& path : loose) {
        Base::FileInfo fi(path);
        const std::string hash = hashFile(path.c_str());
        if (hash.empty()) {
            continue;
        }
        hashed.emplace_back(hash, std::make_pair(path, static_cast<uint64_t>(fi.size())));
    }

    std::lock_guard<std::mutex> guard(_mutex);
    int highest = 0;
    for (const auto& segment : kept) {
        highest = std::max(highest, segment->number);
        for (const auto& member : segment->byHash) {
            auto on = _where.find(member.first);
            if (on == _where.end()) {
                ++found;
                _where.emplace(member.first, segment->number);
            }
            else if (on->second < segment->number) {
                on->second = segment->number;   // the newest segment wins
            }
        }
        _segments[segment->number] = segment;
        _archives.push_back(segment->file);
    }
    _nextSegment = std::max(_nextSegment, highest + 1);
    for (auto& entry : hashed) {
        if (_where.count(entry.first) || _recoveredLoose.count(entry.first)) {
            Base::FileInfo(entry.second.first).deleteFile();   // a copy
            continue;
        }
        ++found;
        _recoveredLoose.emplace(entry.first, entry.second);
    }
    return found;
}

FileBlobHandle FileBlobManager::recovered(const std::string& hash)
{
    std::lock_guard<std::mutex> guard(_mutex);
    auto it = _blobs.find(hash);
    if (it != _blobs.end()) {
        if (auto live = it->second.lock()) {
            return live;
        }
    }
    auto on = _where.find(hash);
    if (on != _where.end()) {
        auto seg = _segments.find(resolveSegment(on->second));
        if (seg != _segments.end()) {
            auto member = seg->second->byHash.find(hash);
            if (member != seg->second->byHash.end()) {
                const auto& entry = seg->second->file->entries()[member->second];
                const auto dot = entry.name.find('.');
                const std::string ext =
                    dot == std::string::npos ? std::string() : entry.name.substr(dot + 1);
                return makePacked(hash, entry.size, ext, nullptr, seg->first);
            }
        }
    }
    auto file = _recoveredLoose.find(hash);
    if (file != _recoveredLoose.end()) {
        FileBlobHandle blob = make(hash, file->second.first, file->second.second);
        _recoveredLoose.erase(file);
        return blob;
    }
    return {};
}

void FileBlobManager::endRecovery()
{
    _original.reset();
    std::unordered_map<std::string, std::pair<std::string, uint64_t>> left;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        left.swap(_recoveredLoose);
    }
    for (const auto& entry : left) {
        Base::FileInfo(entry.second.first).deleteFile();
    }
    // A segment whose members nothing took is dead space: the worker's
    // first pass deletes it, or rewrites it when some of it is live.
    if (!_segments.empty()) {
        scheduleMaintenance();
    }
}

void FileBlobManager::makeDurable(const std::vector<FileBlobHandle>& blobs)
{
    bool pending = false;
    {
        std::lock_guard<std::mutex> guard(_mutex);
        for (const auto& blob : blobs) {
            if (blob && blob->_owner == this && blob->_packed && blob->_segment == 0) {
                pending = true;
                break;
            }
        }
    }
    if (!pending) {
        return;
    }
    std::lock_guard<std::mutex> writing(_writeMutex);
    flushLocked();
}
