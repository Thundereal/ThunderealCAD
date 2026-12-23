// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cstdint>
#include <istream>
#include <map>
#include <vector>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>

#include "UnreadAtOpening.h"
#include "Application.h"
#include "Document.h"
#include "DocumentObject.h"
#include "Property.h"

FC_LOG_LEVEL_INIT("App", true, true)

namespace
{

/// By document, for as long as it is open and not read again
std::map<const App::Document*, std::vector<std::string>>& unread()
{
    static std::map<const App::Document*, std::vector<std::string>> all;
    static const bool connected = [] {
        auto forget = [](const App::Document& doc) { all.erase(&doc); };
        App::GetApplication().signalDeleteDocument.connect(forget);
        App::GetApplication().signalStartRestoreDocument.connect(forget);
        return true;
    }();
    (void)connected;
    return all;
}

}  // namespace

void App::noteUnread(const Property& prop, const std::string& kind)
{
    auto obj = freecad_cast<DocumentObject*>(prop.getContainer());
    const std::string what =
        kind + " of '" + (obj ? obj->Label.getStrValue() : prop.getFullName()) + "'";
    FC_ERR("could not read " << what << " whole: the disk of the temporary files may be full. It "
           "is kept as it is in the file, and saved with the document");
    if (obj && obj->getDocument()) {
        unread()[obj->getDocument()].push_back(what);
    }
}

const std::vector<std::string>& App::unreadAtOpening(const Document& doc)
{
    static const std::vector<std::string> none;
    auto it = unread().find(&doc);
    return it == unread().end() ? none : it->second;
}

bool App::stageWhole(std::istream& from, const Base::FileInfo& to, std::string& all)
{
    all.clear();
    std::streambuf* source = from.rdbuf();
    std::vector<char> piece(1 << 20);
    std::uint64_t there = 0;  // so much is in the file
    std::string lost;         // and this piece is not
    {
        Base::ofstream file(to, std::ios::out | std::ios::binary | std::ios::trunc);
        std::streamsize got = 0;
        while (from && (got = source->sgetn(piece.data(), std::streamsize(piece.size()))) > 0) {
            if (file.write(piece.data(), got) && file.flush()
                && to.size() == there + std::uint64_t(got)) {
                there += std::uint64_t(got);
                continue;
            }
            lost.assign(piece.data(), std::size_t(got));
            break;
        }
        file.close();
        if (lost.empty() && file) {
            return true;
        }
    }
    // The start is in the file, the rest is still to be read
    Base::ifstream start(to, std::ios::in | std::ios::binary);
    all.resize(there);
    start.read(all.data(), std::streamsize(there));
    if (std::uint64_t(start.gcount()) != there) {
        THROWM(Base::FileException, "Cannot read what was just written", to);
    }
    all += lost;
    std::streamsize got = 0;
    while ((got = source->sgetn(piece.data(), std::streamsize(piece.size()))) > 0) {
        all.append(piece.data(), std::size_t(got));
    }
    return false;
}
