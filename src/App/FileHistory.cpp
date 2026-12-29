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

#ifndef _PreComp_
# include <cstring>
# include <iterator>
# include <map>
# include <mutex>
# include <sstream>
#endif

#ifdef FC_OS_WIN32
# include <windows.h>
#endif

#include <filesystem>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>

#include <zipios++/zipios-config.h>
#include <zipios++/zipfile.h>

#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Reader.h>
#include <Base/Uuid.h>

#include "FileHistory.h"
#include "Application.h"
#include "Document.h"
#include "FileBlobManager.h"
#include "TransactionLog.h"
#include "TransactionStore.h"

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

namespace {

/// The registry: canonical path -> the history of that file. Main thread,
/// but guarded anyway: a history can die on whatever thread drops it last.
std::mutex& registryMutex()
{
    static std::mutex mutex;
    return mutex;
}

std::map<std::string, std::weak_ptr<FileHistory>>& registry()
{
    static std::map<std::string, std::weak_ptr<FileHistory>> map;
    return map;
}

} // namespace

FileHistory::FileHistory(Document& home)
    : _home(&home)
    , _dir(home.TransientDir.getStrValue())
{}

FileHistory::FileHistory(const std::string& dir)
    : _dir(dir)
{}

std::shared_ptr<FileHistory> FileHistory::create(Document& home)
{
    return std::shared_ptr<FileHistory>(new FileHistory(home));
}

namespace {

/// What openFile() needs of a file's Document.xml: the document's own
/// properties, before any object's.
struct FileFacts
{
    int schema {0};
    std::string label;
    std::string version;        ///< "<num> <save id>"
    std::string lastModified;
    std::string lastModifiedBy;
    std::string program;        ///< the root's `ProgramVersion`
    std::string uid;
    std::string created;
    std::string historyDb;
    /// A folder's history, a file beside Document.xml (sec 38.9).
    std::string historyFile;
};

std::string unescapeXml(const std::string& s)
{
    std::string out;
    for (size_t i = 0; i < s.size(); ++i) {
        if (s[i] != '&') {
            out += s[i];
            continue;
        }
        static const std::pair<const char*, char> named[] = {
            {"&quot;", '"'}, {"&amp;", '&'}, {"&lt;", '<'}, {"&gt;", '>'}, {"&apos;", '\''}};
        bool done = false;
        for (const auto& n : named) {
            const size_t len = std::strlen(n.first);
            if (s.compare(i, len, n.first) == 0) {
                out += n.second;
                i += len - 1;
                done = true;
                break;
            }
        }
        if (!done)
            out += s[i];
    }
    return out;
}

/// The value of attribute `attr` of the first element after `from` in
/// `xml`, before `limit`; empty when there is none.
std::string attributeAfter(const std::string& xml, size_t from, size_t limit, const char* attr)
{
    const std::string key = std::string(attr) + "=\"";
    const size_t a = xml.find(key, from);
    if (a == std::string::npos || a >= limit)
        return {};
    const size_t start = a + key.size();
    const size_t end = xml.find('"', start);
    if (end == std::string::npos)
        return {};
    return unescapeXml(xml.substr(start, end - start));
}

bool readFacts(const std::string& xml, FileFacts& facts)
{
    // The document's own properties come first; an object's Label must not
    // be taken for the document's.
    size_t limit = xml.find("<Objects");
    if (limit == std::string::npos)
        limit = xml.size();
    // The root is FCDocument in this fork, Document upstream.
    size_t doc = xml.find("<FCDocument ");
    if (doc == std::string::npos)
        doc = xml.find("<Document ");
    if (doc == std::string::npos || doc >= limit)
        return false;
    const std::string schema = attributeAfter(xml, doc, xml.find('>', doc), "SchemaVersion");
    facts.schema = schema.empty() ? 0 : std::atoi(schema.c_str());
    facts.program = attributeAfter(xml, doc, xml.find('>', doc), "ProgramVersion");
    auto property = [&](const char* name) -> size_t {
        const std::string key = std::string("<Property name=\"") + name + "\"";
        const size_t at = xml.find(key);
        return at < limit ? at : std::string::npos;
    };
    auto value = [&](const char* name) -> std::string {
        const size_t at = property(name);
        if (at == std::string::npos)
            return {};
        const size_t end = xml.find("</Property>", at);
        return attributeAfter(xml, at + 1, end, "value");
    };
    // This fork's files say it at the root, all files as the property
    facts.uid = attributeAfter(xml, doc, xml.find('>', doc), "Uid");
    if (facts.uid.empty())
        facts.uid = value("Uid");
    facts.created = value("CreationDate");
    facts.label = value("Label");
    facts.version = value("Version");
    facts.lastModified = value("LastModifiedDate");
    facts.lastModifiedBy = value("LastModifiedBy");
    const size_t history = property("History");
    if (history != std::string::npos) {
        const size_t end = xml.find("</Property>", history);
        const size_t element = xml.find("<History", history);
        if (element != std::string::npos && element < end) {
            const size_t close = xml.find('>', element);
            facts.historyDb = attributeAfter(xml, element, close, "db");
            if (facts.historyDb.empty())
                facts.historyFile = attributeAfter(xml, element, close, "file");
        }
    }
    return true;
}

/// The Document.xml of the document at `path`, a file or a folder; false,
/// with `reason` set, when there is none
bool readDocumentXml(const std::string& path, std::string& docXml, std::string* reason)
{
    auto fail = [reason](const std::string& why) {
        if (reason)
            *reason = why;
        return false;
    };
    Base::FileInfo fi(path);
    if (!fi.exists())
        return fail("no such file");
    if (fi.isDir()) {
        // A document saved as a folder (sec 29.8): its Document.xml is a
        // file there.
        QFile in(QString::fromStdString(path + "/Document.xml"));
        if (!in.open(QIODevice::ReadOnly))
            return fail("no Document.xml");
        docXml = in.readAll().toStdString();
    }
    else {
        try {
            zipios::ZipFile zip(path);
            if (!zip.isValid())
                return fail("not a document archive");
            std::unique_ptr<std::istream> in(zip.getInputStream("Document.xml"));
            if (!in)
                return fail("no Document.xml");
            // From the buffer, where what cannot be unpacked throws: a stream
            // takes it for the end (register 1398)
            docXml.assign(std::istreambuf_iterator<char>(*in), std::istreambuf_iterator<char>());
        }
        catch (const std::exception& e) {
            return fail(std::string("cannot read the archive: ") + e.what());
        }
    }
    return true;
}

} // namespace

std::set<std::string> FileHistory::objectUidsOf(const std::string& xml)
{
    std::set<std::string> uids;
    const std::string tag = "<Object ";
    const std::string key = " uid=\"";
    for (auto at = xml.find(tag); at != std::string::npos; at = xml.find(tag, at + 1)) {
        const auto end = xml.find('>', at);
        const auto uid = xml.find(key, at);
        if (end == std::string::npos || uid == std::string::npos || uid > end)
            continue;
        const auto from = uid + key.size();
        const auto to = xml.find('"', from);
        if (to != std::string::npos && to > from)
            uids.insert(xml.substr(from, to - from));
    }
    return uids;
}

bool FileHistory::identityOf(const std::string& path, Identity& identity)
{
    std::string docXml;
    FileFacts facts;
    if (!readDocumentXml(path, docXml, nullptr) || !readFacts(docXml, facts))
        return false;
    // Cut off, as while another process writes it: what is missing would
    // read as not in it
    if (docXml.find("</FCDocument>") == std::string::npos
            && docXml.find("</Document>") == std::string::npos)
        return false;
    identity.uid = facts.uid;
    identity.created = facts.created;
    identity.objects = objectUidsOf(docXml);
    return true;
}

bool FileHistory::savedAs(const std::string& path, Saved& saved, std::string* reason)
{
    std::string docXml;
    if (!readDocumentXml(path, docXml, reason))
        return false;
    FileFacts facts;
    if (!readFacts(docXml, facts)) {
        if (reason)
            *reason = "Document.xml cannot be read";
        return false;
    }
    saved = Saved();
    std::istringstream version(facts.version);
    version >> saved.version >> saved.saveId;
    saved.modifiedBy = facts.lastModifiedBy;
    saved.program = facts.program;
    saved.hash = FileBlobManager::hashBytes(docXml);
    saved.history = !facts.historyDb.empty() || !facts.historyFile.empty();
    return true;
}

std::shared_ptr<FileHistory> FileHistory::openFile(const std::string& path, std::string* reason)
{
    auto fail = [reason](const std::string& why) {
        if (reason)
            *reason = why;
        return std::shared_ptr<FileHistory>();
    };
    if (auto open = find(path))
        return open;
    Base::FileInfo fi(path);
    if (!fi.exists())
        return fail("no such file");

    // Document.xml, and the other XML entries a version of it holds (split
    // object files, GuiDocument.xml): the file as found, for its version.
    // A document saved as a folder holds them as files (sec 29.8).
    TransactionLog::Entries entries;
    FileFacts facts;
    try {
        std::unique_ptr<zipios::ZipFile> zip;
        std::vector<std::string> names;
        if (fi.isDir()) {
            const QDir root(QString::fromStdString(path));
            QDirIterator it(root.path(), QDir::Files | QDir::Hidden | QDir::NoDotAndDotDot,
                            QDirIterator::Subdirectories);
            while (it.hasNext()) {
                const std::string name = root.relativeFilePath(it.next()).toStdString();
                // An archive unpacked by hand has the text in front as a file
                if (name != Base::archiveNoteName())
                    names.push_back(name);
            }
        }
        else {
            zip = std::make_unique<zipios::ZipFile>(path);
            if (!zip->isValid())
                return fail("not a document archive");
            bool first = true;
            for (const auto& entry : zip->entries()) {
                // A text in front is no part of the document
                const bool note = std::exchange(first, false)
                    && entry->getName() == Base::archiveNoteName();
                if (!note && !entry->isDirectory())
                    names.push_back(entry->getName());
            }
        }
        auto read = [&zip, &path](const std::string& name, std::string& out) {
            if (!zip) {
                QFile in(QString::fromStdString(path + "/" + name));
                if (!in.open(QIODevice::ReadOnly))
                    return false;
                out = in.readAll().toStdString();
                return true;
            }
            std::unique_ptr<std::istream> in(zip->getInputStream(name));
            if (!in)
                return false;
            // From the buffer, where what cannot be unpacked throws: a stream
            // takes it for the end, and the version had a part of it for the
            // whole (register 1398)
            out.assign(std::istreambuf_iterator<char>(*in), std::istreambuf_iterator<char>());
            return true;
        };
        std::string docXml;
        if (!read("Document.xml", docXml))
            return fail("no Document.xml");
        if (!readFacts(docXml, facts))
            return fail("Document.xml cannot be read");
        if (facts.historyDb.empty() && (facts.historyFile.empty() || !fi.isDir()))
            return fail("the file carries no history");
        entries.emplace_back("Document.xml", std::move(docXml));
        const std::string prefix = FileBlobManager::archivePrefix();
        for (const auto& name : names) {
            // The string table is the file's, not a version's (sec 27.50):
            // read into the history's hasher below.
            if (name == "Document.xml" || name == Document::stringTableName()
                    || (!facts.historyFile.empty()
                        && name.compare(0, facts.historyFile.size(), facts.historyFile) == 0)
                    || name.compare(0, prefix.size(), prefix) == 0
                    || name.compare(0, 11, "thumbnails/") == 0)
                continue;
            // One that cannot be unpacked is not in the version either, as
            // for a document opened (register 1342)
            std::string bytes;
            try {
                if (!read(name, bytes))
                    continue;
            }
            catch (const std::exception& e) {
                FC_WARN("the version of " << path << " as found is without " << name
                        << ", which cannot be read: " << e.what());
                continue;
            }
            entries.emplace_back(name, std::move(bytes));
        }
    }
    catch (const std::exception& e) {
        return fail(std::string("cannot read the archive: ") + e.what());
    }

    // A directory named as a document's transient directory is, so that a
    // crash with only this history open is found by recovery too (sec 25).
    QCryptographicHash hash(QCryptographicHash::Sha1);
    hash.addData(QByteArray::fromStdString(path));
    std::ostringstream dir;
    dir << Application::getUserCachePath() << Application::getExecutableName() << "_Doc_"
        << Base::Uuid::createUuid() << "_" << hash.result().toHex().left(6).constData() << "_"
        << QCoreApplication::applicationPid();
    Base::FileInfo(dir.str()).createDirectories();
    std::shared_ptr<FileHistory> history(new FileHistory(dir.str()));
    if (!history->setPath(path))
        return find(path);
    history->_fileLabel = facts.label.empty() ? fi.fileNamePure() : facts.label;

    auto& blobs = history->blobs();
    if (!blobs.splitArchive(path))
        return fail("the archive's blobs cannot be read");
    struct EndRestore
    {
        FileBlobManager& blobs;
        ~EndRestore() { blobs.endRestore(); }
    } ending {blobs};
    // A folder's history is a file of its own (sec 38.9), an archive's a
    // blob.
    std::string dbPath;
    if (!facts.historyDb.empty()) {
        FileBlobHandle db = blobs.find(facts.historyDb);
        if (!db)
            return fail("the history's database is not in the archive");
        dbPath = db->path();
    }
    else {
        dbPath = path + "/" + facts.historyFile;
        if (!Base::FileInfo(dbPath).exists())
            return fail("the history's database is not in the folder");
    }

    // The guard of 16.4: the save that wrote the copy is the save the file
    // is from. When it is not, the copy's branches are kept closed and the
    // file as found starts a new main (16.6).
    bool matches = false;
    try {
        std::string saveId;
        {
            std::istringstream in(facts.version);
            int64_t num = 0;
            in >> num >> saveId;
        }
        auto copy = TransactionStore::openSQLite(dbPath, true);
        const std::string id = copy->getMeta("save_id");
        matches = !id.empty() && id == saveId && copy->getMeta("save_date") == facts.lastModified;
    }
    catch (const Base::Exception& e) {
        return fail(std::string("the history's database cannot be read: ") + e.what());
    }
    // The file's strings, before anything is read from its history: a
    // version carries none (sec 27.50 item 2).
    history->readTable(path);
    auto& core = TransactionLogCore::of(*history);
    if (!core.adoptEmbedded(dbPath))
        return fail("the history cannot be adopted");
    if (!matches) {
        FC_WARN("the embedded history of " << path
                << " is not the file's (edited elsewhere?): kept as closed branches");
        core.closeAdopted();
    }
    history->_fileVersion = core.recordFile(
        path, entries, TransactionLog::versionBlobs(entries, blobs.restoredEntries()), facts.schema);
    core.flush();
    return history;
}

std::shared_ptr<FileHistory> FileHistory::openReader(const std::string& store,
                                                     const std::string& blobs,
                                                     std::string* reason)
{
    std::ostringstream dir;
    dir << Application::getUserCachePath() << Application::getExecutableName() << "_Reader_"
        << Base::Uuid::createUuid() << "_" << QCoreApplication::applicationPid();
    Base::FileInfo(dir.str()).createDirectories();
    std::shared_ptr<FileHistory> history(new FileHistory(dir.str()));
    // The store's strings go into a hasher of its own before anything is
    // read (TransactionLogCore::loadStrings)
    history->_hasher = new StringHasher;
    try {
        history->_logCore = std::make_shared<TransactionLogCore>(*history, store, blobs);
    }
    catch (const Base::Exception& e) {
        if (reason)
            *reason = std::string("cannot read the store: ") + e.what();
        return {};
    }
    return history;
}

bool FileHistory::readTable(const std::string& path)
{
    std::string bytes;
    if (Base::FileInfo(path).isDir()) {
        // A document saved as a folder (sec 29.8).
        QFile in(QString::fromStdString(path + "/" + Document::stringTableName()));
        if (!in.open(QIODevice::ReadOnly))
            return false;
        bytes = in.readAll().toStdString();
    }
    else {
        try {
            Base::ZipFileReader zip(path);
            if (!zip.hasEntry(Document::stringTableName()))
                return false;
            auto in = zip.openEntry(Document::stringTableName());
            if (!in)
                return false;
            bytes.assign(std::istreambuf_iterator<char>(*in), std::istreambuf_iterator<char>());
        }
        catch (...) {
            return false;
        }
    }
    StringHasherRef table(new StringHasher);
    try {
        std::istringstream in(bytes);
        table->restoreTable(in);
    }
    catch (const Base::Exception& e) {
        FC_ERR("the string table of " << path << " cannot be read: " << e.what());
        return false;
    }
    catch (const std::exception& e) {
        FC_ERR("the string table of " << path << " cannot be read: " << e.what());
        return false;
    }
    if (!_hasher)
        _hasher = table;
    else if (!_hasher->merge(*table)) {
        FC_WARN("the string table of " << path << " disagrees with the file's hasher");
        return false;
    }
    _tables.insert(FileBlobManager::hashBytes(bytes));
    return true;
}

FileHistory::~FileHistory()
{
    setPath(std::string());
    // What ~Document did for its own store: nothing deletes a file held
    // open on Windows, and a segment of the blob store may be; nor may the
    // store's worker write one meanwhile.
    try {
        // The log first: its worker writes into the store and the blob
        // segments until its queue is empty.
        _logCore.reset();
        if (_blobs)
            _blobs->shutdown();
        if (!_dir.empty())
            Base::FileInfo(_dir).deleteDirectoryRecursive();
    }
    catch (const Base::Exception& e) {
        FC_ERR("removing the history directory " << _dir << " failed: " << e.what());
    }
}

void FileHistory::releaseHome(const Document& doc)
{
    if (_home == &doc)
        _home = nullptr;
}

FileBlobManager& FileHistory::blobs()
{
    if (!_blobs)
        _blobs = std::make_unique<FileBlobManager>(this);
    return *_blobs;
}

#ifdef FC_OS_WIN32
namespace {

/// `path`, clean and absolute, is on another computer: a share, or a drive
/// connected to one. By Windows' own table: the network is not asked
bool onNetwork(const QString& path)
{
    if (path.startsWith(QStringLiteral("//")))
        return true;
    const std::wstring root = QDir::toNativeSeparators(path.left(3)).toStdWString();
    return GetDriveTypeW(root.c_str()) == DRIVE_REMOTE;
}

struct FileHandle
{
    /// To ask about the file or folder, not to read it: one that another
    /// program has locked answers too
    explicit FileHandle(const QString& path)
        : handle(CreateFileW(QDir::toNativeSeparators(path).toStdWString().c_str(), 0,
                             FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                             OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr))
    {}
    ~FileHandle()
    {
        if (valid())
            CloseHandle(handle);
    }
    FileHandle(const FileHandle&) = delete;
    FileHandle& operator=(const FileHandle&) = delete;
    bool valid() const { return handle != INVALID_HANDLE_VALUE; }
    HANDLE handle;
};

/// Where Windows has the file or folder `path`; empty where it is not there,
/// or on a volume that has no letter
QString finalPath(const QString& path)
{
    const FileHandle file(path);
    if (!file.valid())
        return {};
    std::wstring out(MAX_PATH, L'\0');
    DWORD size = 0;
    // Too small a buffer is answered with the size it takes
    while ((size = GetFinalPathNameByHandleW(file.handle, out.data(),
                                             static_cast<DWORD>(out.size()), 0)) >= out.size())
        out.resize(size + 1);
    if (!size)
        return {};
    out.resize(size);
    QString res = QString::fromStdWString(out);
    const QString share = QStringLiteral("\\\\?\\UNC\\"), local = QStringLiteral("\\\\?\\");
    if (res.startsWith(share))
        res = QStringLiteral("\\\\") + res.mid(share.size());
    else if (res.startsWith(local))
        res = res.mid(local.size());
    return QDir::fromNativeSeparators(res);
}

/// finalPath() of the nearest folder of `path` that is there, and the rest as
/// given: a save-as's target is known by one name before it is there and after
QString physicalPath(const QString& path)
{
    QString head = path, tail;
    for (;;) {
        QString found = finalPath(head);
        if (!found.isEmpty()) {
            if (!tail.isEmpty() && found.endsWith(QLatin1Char('/')))
                found.chop(1);
            return found + tail;
        }
        const int cut = head.lastIndexOf(QLatin1Char('/'));
        if (cut < 2 || head.size() <= 3)   // "D:/" itself has no answer
            return {};
        tail = head.mid(cut) + tail;
        head.truncate(cut == 2 ? 3 : cut);
    }
}

}   // namespace
#endif

namespace
{

/// Whether the name is a link that an open of the file goes through, or a
/// Windows shortcut. Off Windows the file system is asked and not Qt: on macOS
/// QFileInfo::isSymLink(), and isSymbolicLink() with it, looks for a Finder alias
/// too. No open follows one, so another file than the one read would be meant;
/// and the system's services, which are asked for it, end a process that is
/// forked and has not run a program of its own (register 1404)
bool isLink(const QString& path)
{
#ifdef FC_OS_WIN32
    const QFileInfo info(path);
    return info.isSymbolicLink() || info.isShortcut();
#else
    std::error_code ec;
    return std::filesystem::is_symlink(std::filesystem::path(path.toStdU16String()), ec);
#endif
}

}  // namespace

std::string FileHistory::linkEnd(const std::string& path)
{
    namespace fs = std::filesystem;
    const auto clean = [](fs::path at) {
        // "folder/" names the folder
        if (!at.has_filename() && at.has_relative_path())
            at = at.parent_path();
        // ".." is taken after the folder before it, which may be a link too
        if (at.native().find(fs::path("..").native()) == fs::path::string_type::npos)
            return at;
        std::error_code ec;
        const bool up = at.filename() == "..";
        const fs::path folder = fs::weakly_canonical(up ? at : at.parent_path(), ec);
        if (ec)
            return at;
        return up ? folder : folder / at.filename();
    };
    // As many as Linux goes through
    constexpr int most = 40;
    QString at = QString::fromUtf8(path.c_str());
    for (int step = 0; step <= most; ++step) {
        if (!isLink(at))
            return step ? at.toUtf8().constData() : path;
        std::error_code ec;
        const fs::path link = fs::absolute(fs::path(at.toStdU16String()), ec);
        fs::path next = ec ? fs::path() : fs::read_symlink(link, ec);
        if (ec || next.empty()) {
            // A Windows shortcut, which is a link to Qt alone
            at = QFileInfo(at).symLinkTarget();
            if (at.isEmpty())
                return path;
            continue;
        }
        if (next.is_relative()) {
            const fs::path folder = fs::weakly_canonical(link.parent_path(), ec);
            next = (ec ? link.parent_path() : folder) / next;
        }
        at = QString::fromStdU16String(clean(next).u16string());
    }
    return {};
}

std::string FileHistory::canonicalPath(const std::string& name)
{
    if (name.empty())
        return name;
    std::string path = name;
    // A link to a file that is not there yet is known by that file's name, as it
    // is when the file is there (register 1382)
    if (isLink(QString::fromUtf8(path.c_str()))) {
        // (asked of the end: Qt says on Windows that a link is there, whatever
        // it leads to)
        const std::string end = linkEnd(path);
        if (!end.empty() && !QFileInfo::exists(QString::fromUtf8(end.c_str())))
            path = end;
    }
#ifdef FC_OS_WIN32
    // Qt goes through a symbolic link here, and not through a junction or a
    // subst drive, and it keeps an 8.3 short name (TEMP may be one); a save
    // asks std::filesystem, which goes through all of them. So a document
    // saved through a junction was in two places at once (register 1094).
    // A server is not asked for more than Qt asks it
    const QString given =
        QDir::cleanPath(QFileInfo(QString::fromUtf8(path.c_str())).absoluteFilePath());
    if (!onNetwork(given)) {
        const QString physical = physicalPath(given);
        if (!physical.isEmpty())
            return physical.toUtf8().constData();
    }
#endif
    // Qt's canonical form, the one the rest of App compares and makes links
    // relative by.
    QFileInfo info(QDir::cleanPath(QString::fromUtf8(path.c_str())));
    QString canonical = info.canonicalFilePath();
    if (canonical.isEmpty()) {
        // Not there yet (a save-as's target): its folder resolved, so that
        // the name it is known by before it exists is the one after (sec
        // 38.21 P).
        const QString clean = QDir::cleanPath(info.absoluteFilePath());
        const QFileInfo abs(clean);
        const QString dir = QDir(abs.absolutePath()).canonicalPath();
        canonical = dir.isEmpty() ? clean : QDir(dir).filePath(abs.fileName());
    }
    return canonical.toUtf8().constData();
}

#ifdef FC_OS_WIN32
namespace {
/// `canonical` with every 8.3 short name of it long, as far as it exists:
/// what is not there yet keeps its name after its longest existing parent.
QString longForm(const QString& canonical)
{
    QString head = QDir::toNativeSeparators(canonical);
    QString tail;
    while (!head.isEmpty()) {
        const auto* in = reinterpret_cast<const wchar_t*>(head.utf16());
        DWORD size = GetLongPathNameW(in, nullptr, 0);
        if (size) {
            std::wstring out(size, L'\0');
            size = GetLongPathNameW(in, out.data(), size);
            if (size) {
                out.resize(size);
                return QDir::fromNativeSeparators(QString::fromWCharArray(out.c_str()) + tail);
            }
        }
        const int cut = head.lastIndexOf(QLatin1Char('\\'));
        if (cut <= 0)
            break;
        tail = head.mid(cut) + tail;
        head.truncate(cut);
    }
    return canonical;
}
}   // namespace
#endif

namespace {
#ifdef FC_OS_WIN32
/// `path` by the share its drive's letter stands for, if it does. From
/// Windows' own table, such as \Device\Mup\;LanmanRedirector\;Z:0123\server\share
QString byShare(const QString& path)
{
    if (path.size() < 2 || path[1] != QLatin1Char(':') || !onNetwork(path))
        return path;
    const std::wstring drive = path.left(2).toStdWString();
    wchar_t buffer[1024];
    if (!QueryDosDeviceW(drive.c_str(), buffer, 1024))
        return path;
    const QString device = QString::fromWCharArray(buffer);
    const int mark = device.lastIndexOf(QStringLiteral("\\;") + path.left(2), -1,
                                        Qt::CaseInsensitive);
    const int cut = mark < 0 ? -1 : device.indexOf(QLatin1Char('\\'), mark + 1);
    if (cut < 0)
        return path;
    return QStringLiteral("/") + QDir::fromNativeSeparators(device.mid(cut)) + path.mid(2);
}

/// Whether `folder` has "a" and "A" as two files, as a user may set it for one
/// (Windows Subsystem for Linux does). Asked once
bool tellsCaseApart(const QString& folder)
{
    static std::mutex mutex;
    static std::map<QString, bool> known;
    std::lock_guard<std::mutex> lock(mutex);
    auto it = known.find(folder);
    if (it != known.end())
        return it->second;
    const FileHandle file(folder);
    if (!file.valid())
        return false;
    // FileCaseSensitiveInfo, FILE_CS_FLAG_CASE_SENSITIVE_DIR: not in every SDK
    ULONG flags = 0;
    const bool res = GetFileInformationByHandleEx(
                         file.handle, static_cast<FILE_INFO_BY_HANDLE_CLASS>(23), &flags,
                         sizeof(flags)) && (flags & 1);
    known.emplace(folder, res);
    return res;
}
#endif

/// One key for one file, however a canonical path of it is spelled: on
/// Windows by the share, the long form, and case folded but for the file's
/// own name where its folder tells cases apart. The registry keys by it.
std::string identityKey(const std::string& canonical)
{
#ifdef FC_OS_WIN32
    if (canonical.empty())
        return canonical;
    QString key = QString::fromUtf8(canonical.c_str());
    if (onNetwork(key)) {
        // No more asked of a server than its long names, as ever
        return byShare(longForm(key)).toLower().toUtf8().constData();
    }
    const int cut = key.lastIndexOf(QLatin1Char('/'));
    const QString low = key.toLower();
    if (cut > 0 && low.mid(cut) != key.mid(cut) && tellsCaseApart(key.left(cut)))
        return (low.left(cut) + key.mid(cut)).toUtf8().constData();
    return low.toUtf8().constData();
#else
    return canonical;
#endif
}
}   // namespace

bool FileHistory::samePath(const std::string& a, const std::string& b)
{
    const std::string ca = canonicalPath(a);
    const std::string cb = canonicalPath(b);
    if (ca == cb)
        return true;
    if (ca.empty() || cb.empty())
        return false;
    return identityKey(ca) == identityKey(cb);
}

std::string FileHistory::pathKey(const std::string& path)
{
    return identityKey(canonicalPath(path));
}

bool FileHistory::setPath(const std::string& path)
{
    const std::string canonical = canonicalPath(path);
    const std::string key = identityKey(canonical);
    std::lock_guard<std::mutex> lock(registryMutex());
    auto& map = registry();
    if (canonical == _path)
        return true;
    if (!key.empty()) {
        auto it = map.find(key);
        if (it != map.end()) {
            auto other = it->second.lock();
            if (other && other.get() != this) {
                FC_WARN("the file " << canonical << " has a history already; not registering another");
                return false;
            }
        }
    }
    if (!_path.empty()) {
        auto it = map.find(identityKey(_path));
        if (it != map.end()) {
            auto other = it->second.lock();
            if (!other || other.get() == this)
                map.erase(it);
        }
    }
    _path = canonical;
    if (!key.empty()) {
        map[key] = weak_from_this();
    }
    return true;
}

namespace
{

bool allDigits(const std::string& s, size_t from)
{
    // Up to 18 digits: what an int64_t takes without a range check.
    if (from >= s.size() || s.size() - from > 18)
        return false;
    for (size_t i = from; i < s.size(); ++i) {
        if (s[i] < '0' || s[i] > '9')
            return false;
    }
    return true;
}

/// What follows the file: `@v<num>`, `@<branch>@v<num>` or `@<branch>@`.
bool parseTail(const std::string& tail, FileHistory::NameParts& parts)
{
    if (tail.size() < 2 || tail[0] != '@')
        return false;
    if (tail[1] == 'v' && allDigits(tail, 2)) {
        parts.branch.clear();
        parts.version = std::stoll(tail.substr(2));
        return parts.version > 0;
    }
    if (tail.back() == '@') {
        parts.branch = tail.substr(1, tail.size() - 2);
        parts.version = 0;
        return !parts.branch.empty();
    }
    const size_t at = tail.rfind("@v");
    if (at == 0 || at == std::string::npos || !allDigits(tail, at + 2))
        return false;
    parts.branch = tail.substr(1, at - 1);
    parts.version = std::stoll(tail.substr(at + 2));
    return !parts.branch.empty() && parts.version > 0;
}

} // namespace

bool FileHistory::parseName(const std::string& name, NameParts& parts)
{
    if (name.empty() || Base::FileInfo(name).exists())
        return false;
    // The longest prefix that is the file: a branch name may hold `@`.
    for (size_t at = name.rfind('@'); at != std::string::npos && at > 0;
         at = name.rfind('@', at - 1)) {
        const std::string file = name.substr(0, at);
        if (!Base::FileInfo(file).exists() && !find(file))
            continue;
        NameParts found;
        if (!parseTail(name.substr(at), found))
            return false;
        found.file = file;
        parts = std::move(found);
        return true;
    }
    // A file that is gone and has no history open: the frozen form only, as
    // before names carried a branch.
    const size_t at = name.rfind("@v");
    if (at == 0 || at == std::string::npos || !allDigits(name, at + 2))
        return false;
    NameParts found;
    found.file = name.substr(0, at);
    found.version = std::stoll(name.substr(at + 2));
    if (found.version <= 0)
        return false;
    parts = std::move(found);
    return true;
}

int64_t FileHistory::splitVersion(std::string& path)
{
    NameParts parts;
    if (!parseName(path, parts))
        return 0;
    path = parts.file;
    return parts.branch.empty() ? parts.version : -1;
}

bool FileHistory::findVersion(const std::string& path, int64_t num, const std::string& uuid,
                              std::shared_ptr<FileHistory>& history, std::string& reason)
{
    history = openFile(path, &reason);
    if (!history)
        return false;
    LogVersion version;
    if (!TransactionLogCore::of(*history).store().getVersion(num, version)) {
        reason = "it has no version " + std::to_string(num);
        return false;
    }
    if (!uuid.empty() && version.uuid != uuid) {
        reason = "its version " + std::to_string(num) + " is another history's";
        return false;
    }
    return true;
}

std::shared_ptr<FileHistory> FileHistory::find(const std::string& path)
{
    const std::string key = identityKey(canonicalPath(path));
    if (key.empty())
        return {};
    std::lock_guard<std::mutex> lock(registryMutex());
    auto& map = registry();
    auto it = map.find(key);
    if (it == map.end())
        return {};
    auto history = it->second.lock();
    if (!history)
        map.erase(it);
    return history;
}
