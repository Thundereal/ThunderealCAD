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
# include <cctype>
# include <set>
#endif

#include <QDir>
#include <QFileInfo>

#include <nlohmann/json.hpp>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>

#include "Application.h"
#include "Document.h"
#include "ExportSet.h"
#include "FileHistory.h"
#include "PropertyLinks.h"

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

namespace
{
thread_local ExportSetPaths* _ExportSetPaths = nullptr;

QString qs(const std::string& s)
{
    return QString::fromUtf8(s.c_str());
}

std::string ss(const QString& s)
{
    return s.toUtf8().constData();
}

/// A file left in its library, with the library and the path under it.
struct Kept
{
    Document* document;
    std::string library;
    std::string libraryFile;
};

/// The documents `top`'s links reach, transitively, `top` first: those
/// copied, and with `keepLibraries`, those left in their library -- reached
/// from the copied only by library links, and not the top. Their own links
/// are not followed: they stay where they link.
struct Closure
{
    std::vector<Document*> copied;
    std::vector<Kept> kept;
};

Closure closureOf(Document& top, bool keepLibraries)
{
    Closure c;
    c.copied.push_back(&top);
    std::set<Document*> copied {&top};
    std::map<Document*, Kept> kept;
    std::vector<Document*> keptOrder;
    for (std::size_t i = 0; i < c.copied.size(); ++i) {
        for (const auto& [doc, linked] : PropertyXLink::getLinkedDocuments(c.copied[i])) {
            if (!doc || copied.count(doc))
                continue;
            if (keepLibraries && linked.library) {
                if (kept.emplace(doc, Kept {doc, linked.libName, linked.libFile}).second)
                    keptOrder.push_back(doc);
                continue;
            }
            // A plain link to it from a copied document, though another
            // reached it by its library: copied, so that one links the copy.
            copied.insert(doc);
            c.copied.push_back(doc);
        }
    }
    for (auto doc : keptOrder) {
        if (!copied.count(doc))
            c.kept.push_back(kept[doc]);
    }
    return c;
}

/// A document of the set read in part (sec 35 L8, or a plain file opened
/// for links) is read again whole: a copy is of the whole file. False when
/// none was.
bool readWhole(const std::vector<Document*>& docs)
{
    bool any = false;
    for (auto doc : docs) {
        if (!doc->testStatus(Document::PartialDoc))
            continue;
        any = true;
        // A version's too, by its name: the application reads it whole and
        // names it as asked, as the links that hold it spell it -- through
        // FileHistory::openFile it came back named as the history spells
        // the file, /private/var/... for /var/... on macOS, and no link of
        // the set found it
        const std::string name = doc->FileName.getStrValue();
        GetApplication().openDocument(name.c_str(), false);
    }
    return any;
}

/// `<dir>/<stem><tail><ext>` of `rel`.
std::string withTail(const std::string& rel, const std::string& tail)
{
    const QFileInfo info(qs(rel));
    const QString dir = info.path();
    QString name = info.completeBaseName() + qs(tail);
    if (!info.suffix().isEmpty())
        name += QStringLiteral(".") + info.suffix();
    return ss(dir == QStringLiteral(".") ? name : dir + QStringLiteral("/") + name);
}

/// A name in a branch's or a version's file name: what a file system takes.
std::string fileSafe(const std::string& name)
{
    std::string out;
    for (char c : name)
        out += (std::isalnum(static_cast<unsigned char>(c)) || c == '-' || c == '_') ? c : '_';
    return out;
}

}  // namespace

ExportSetPaths::ExportSetPaths(std::map<const Document*, std::string> files)
    : _files(std::move(files))
    , _outer(_ExportSetPaths)
{
    _ExportSetPaths = this;
}

ExportSetPaths::~ExportSetPaths()
{
    _ExportSetPaths = _outer;
}

namespace
{
CopyPaths* _CopyPaths = nullptr;
const Document* _CopyWaysKept = nullptr;
}

CopyWaysKept::CopyWaysKept(const Document* doc)
    : _outer(_CopyWaysKept)
{
    _CopyWaysKept = doc;
}

CopyWaysKept::~CopyWaysKept()
{
    _CopyWaysKept = _outer;
}

CopyPaths::CopyPaths(const Document* doc, std::string file)
    : _doc(doc)
    , _file(std::move(file))
    , _outer(_CopyPaths)
{
    _CopyPaths = this;
}

CopyPaths::~CopyPaths()
{
    _CopyPaths = _outer;
}

const char* CopyPaths::fileOf(const Document* owner)
{
    if (!owner || owner == _CopyWaysKept || ExportSetPaths::writingCopyOf(owner))
        return nullptr;
    for (auto scope = _CopyPaths; scope; scope = scope->_outer) {
        if (scope->_doc == owner)
            return scope->_file.empty() ? nullptr : scope->_file.c_str();
    }
    return nullptr;
}

void ExportSetPaths::writing(const Document* doc)
{
    if (_ExportSetPaths)
        _ExportSetPaths->_writing = doc;
}

bool ExportSetPaths::writingCopyOf(const Document* owner)
{
    return _ExportSetPaths && owner && _ExportSetPaths->_writing == owner;
}

std::string ExportSetPaths::pathTo(const Document* owner, const Document* target)
{
    auto scope = _ExportSetPaths;
    if (!scope || !owner || !target || scope->_writing != owner)
        return {};
    auto own = scope->_files.find(owner);
    auto it = scope->_files.find(target);
    if (own == scope->_files.end() || it == scope->_files.end())
        return {};
    // Between the two as they physically are: one may be spelt through a
    // folder link the other is not (/var/... and /private/var/... on macOS),
    // and from one spelling to the other is no relative path at all
    return ss(QFileInfo(qs(FileHistory::canonicalPath(own->second)))
                  .absoluteDir()
                  .relativeFilePath(qs(FileHistory::canonicalPath(it->second))));
}

const char* App::exportSetManifestName()
{
    return "FreeCAD-set.json";
}

ExportSetResult App::planLinkedSet(Document& top, const ExportSetOptions& options)
{
    // docs/TransactionLogJournal.md sec 35 L7.
    const std::string topFile = top.FileName.getStrValue();
    FileHistory::NameParts topParts;
    if (topFile.empty())
        THROWM(Base::RuntimeError, "'" + std::string(top.Label.getValue())
                                       + "' has no file: save it before its set is exported");
    const std::string topPath = FileHistory::parseName(topFile, topParts) ? topParts.file : topFile;

    Closure closure = closureOf(top, options.keepLibraries);
    for (int i = 0; i < 4 && readWhole(closure.copied); ++i)
        closure = closureOf(top, options.keepLibraries);
    const std::vector<Document*>& docs = closure.copied;
    for (auto doc : docs) {
        if (doc->testStatus(Document::PartialDoc))
            THROWM(Base::RuntimeError, "'" + std::string(doc->Label.getValue())
                                           + "' cannot be read whole");
        if (doc->FileName.getStrValue().empty())
            THROWM(Base::RuntimeError, "'" + std::string(doc->Label.getValue())
                                           + "' has no file: save it before the set is exported");
    }

    // Q6, Q5 (sec 35.6): the layout under the top's folder kept; what lies
    // outside under _external/; a version or a branch a file of its own.
    const QDir topDir = QFileInfo(qs(topPath)).absoluteDir();
    std::set<std::string> taken;
    ExportSetResult result;
    // The file, and the branch and version of a version's or a branch's
    // document; whether it is one.
    auto describe = [](Document* doc, ExportSetFile& f, FileHistory::NameParts& parts) {
        f.document = doc;
        f.uid = doc->Uid.getValueStr();
        const std::string name = doc->FileName.getStrValue();
        const bool named = doc->testStatus(Document::VersionDoc)
            && FileHistory::parseName(name, parts);
        f.file = named ? parts.file : name;
        if (named) {
            f.branch = parts.branch;
            f.version = parts.version;
        }
        return named;
    };
    for (auto doc : docs) {
        ExportSetFile f;
        FileHistory::NameParts parts;
        const bool named = describe(doc, f, parts);
        const QString abs = QFileInfo(qs(f.file)).absoluteFilePath();
        QString rel = topDir.relativeFilePath(abs);
        auto outside = [](const QString& r) {
            return r.startsWith(QStringLiteral("..")) || QFileInfo(r).isAbsolute();
        };
        if (outside(rel)) {
            // Spelt through a folder link one way and not the other -- a
            // version's file is the history's key, /private/var/... for a
            // top at /var/... -- it may be inside all the same: asked again
            // of the two as they physically are
            const QString physical =
                QFileInfo(qs(FileHistory::canonicalPath(topPath))).absoluteDir().relativeFilePath(
                    qs(FileHistory::canonicalPath(ss(abs))));
            if (!outside(physical))
                rel = physical;
        }
        if (outside(rel))
            rel = QStringLiteral("_external/") + QFileInfo(abs).fileName();
        // Under the ending of the format it is written in: one renamed by hand
        // has the other's (register 1220)
        std::string path = Document::fileNameForSchema(ss(rel), doc->getSaveSchemaVersion());
        if (named) {
            std::string tail;
            if (!parts.branch.empty())
                tail += "." + fileSafe(parts.branch);
            if (parts.version > 0)
                tail += ".v" + std::to_string(parts.version);
            path = withTail(path, tail);
        }
        const std::string wanted = path;
        for (int n = 2; taken.count(path); ++n)
            path = withTail(wanted, "~" + std::to_string(n));
        taken.insert(path);
        f.path = path;
        result.files.push_back(std::move(f));
    }
    // LibraryPaths.md step 4: left in the library, nothing written.
    for (const auto& k : closure.kept) {
        ExportSetFile f;
        FileHistory::NameParts parts;
        describe(k.document, f, parts);
        f.library = k.library;
        f.libraryFile = k.libraryFile;
        result.files.push_back(std::move(f));
    }
    return result;
}

ExportSetResult App::exportLinkedSet(Document& top, const std::string& folder,
                                     const ExportSetOptions& options)
{
    ExportSetResult result = planLinkedSet(top, options);
    QDir out(qs(folder));
    if (out.exists() && !options.overwrite
            && !out.entryList(QDir::AllEntries | QDir::NoDotAndDotDot | QDir::Hidden).isEmpty())
        THROWM(Base::FileException, "the folder is not empty", folder.c_str());
    if (!out.mkpath(QStringLiteral(".")))
        THROWM(Base::FileException, "cannot make the folder", folder.c_str());

    std::map<const Document*, std::string> files;
    for (const auto& f : result.files) {
        if (!f.path.empty())
            files[f.document] = ss(out.absoluteFilePath(qs(f.path)));
    }
    {
        ExportSetPaths scope(files);
        for (std::size_t i = 0; i < result.files.size(); ++i) {
            if (result.files[i].path.empty())
                continue;
            Document* doc = result.files[i].document;
            const std::string& dest = files[doc];
            QDir().mkpath(QFileInfo(qs(dest)).absolutePath());
            ExportSetPaths::writing(doc);
            if (!doc->saveCopy(dest.c_str(), options.withHistory))
                THROWM(Base::FileException, "cannot write the copy", dest.c_str());
            FileHistory::Saved saved;
            if (FileHistory::savedAs(dest, saved))
                result.files[i].saveId = saved.saveId;
        }
    }

    // What pairs a file brought back with the one here (L3 item 3); not
    // needed by anyone who only opens the set.
    nlohmann::json j;
    j["format"] = 1;
    j["top"] = result.files.front().path;
    j["history"] = options.withHistory;
    // A file left in its library is listed apart, by its library: nothing
    // of it is in the folder.
    auto list = nlohmann::json::array();
    auto libraries = nlohmann::json::array();
    for (const auto& f : result.files) {
        nlohmann::json e;
        if (f.path.empty()) {
            e["lib"] = f.library;
            e["libfile"] = f.libraryFile;
        }
        else
            e["path"] = f.path;
        e["file"] = f.file;
        if (!f.branch.empty())
            e["branch"] = f.branch;
        if (f.version > 0)
            e["version"] = f.version;
        if (!f.path.empty())
            e["save_id"] = f.saveId;
        e["uid"] = f.uid;
        (f.path.empty() ? libraries : list).push_back(std::move(e));
    }
    j["files"] = std::move(list);
    if (!libraries.empty())
        j["library"] = std::move(libraries);
    result.manifest = ss(out.absoluteFilePath(QString::fromLatin1(exportSetManifestName())));
    Base::ofstream manifest(Base::FileInfo(result.manifest), std::ios::out | std::ios::trunc);
    manifest << j.dump(2) << '\n';
    if (!manifest)
        THROWM(Base::FileException, "cannot write the manifest", result.manifest.c_str());
    FC_LOG("set of " << top.FileName.getStrValue() << ": " << result.files.size() << " files to " << folder);
    return result;
}
