/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU Library General Public License (LGPL)   *
 *   as published by the Free Software Foundation; either version 2 of     *
 *   the License, or (at your option) any later version.                   *
 *   for detail see the LICENCE text file.                                 *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful,            *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with FreeCAD; if not, write to the Free Software        *
 *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
 *   USA                                                                   *
 *                                                                         *
 ***************************************************************************/


#include "PreCompiled.h"

#ifndef _PreComp_
#include <algorithm>
#include <cassert>
#include <memory>
#include <xercesc/dom/DOM.hpp>
#include <xercesc/framework/LocalFileFormatTarget.hpp>
#include <xercesc/framework/LocalFileInputSource.hpp>
#include <xercesc/framework/MemBufFormatTarget.hpp>
#include <xercesc/framework/MemBufInputSource.hpp>
#include <xercesc/parsers/XercesDOMParser.hpp>
#include <xercesc/sax/ErrorHandler.hpp>
#include <xercesc/sax/SAXParseException.hpp>
#include <sstream>
#include <string>
#include <utility>
#endif

#ifdef FC_OS_LINUX
#include <unistd.h>
#endif

#include <boost/algorithm/string.hpp>

#include <chrono>
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <set>
#include <iterator>
#include <system_error>
#include <thread>
#include <vector>
#ifdef FC_OS_WIN32
#include <process.h>
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <unistd.h>
#endif

#include "Parameter.h"
#include "Parameter.inl"
#include "ParameterSessionOnly.h"
#include "Console.h"
#include "Exception.h"
#include "FileInfo.h"
#include "StringUtils.h"
#include "Tools.h"

FC_LOG_LEVEL_INIT("Parameter", true, true)


XERCES_CPP_NAMESPACE_USE
using namespace Base;


#include "XMLTools.h"
#include "XmlText.h"

//**************************************************************************
//**************************************************************************
// private classes declaration:
// - DOMTreeErrorReporter
// - StrX
// - DOMPrintFilter
// - DOMPrintErrorHandler
// - XStr
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++


class DOMTreeErrorReporter: public ErrorHandler
{
public:
    // -----------------------------------------------------------------------
    //  Implementation of the error handler interface
    // -----------------------------------------------------------------------
    void warning(const SAXParseException& toCatch) override;
    void error(const SAXParseException& toCatch) override;
    void fatalError(const SAXParseException& toCatch) override;
    void resetErrors() override;

    // -----------------------------------------------------------------------
    //  Getter methods
    // -----------------------------------------------------------------------
    bool getSawErrors() const;
    /// What the first error said, with where it was; empty when none
    std::string firstMessage;

    // -----------------------------------------------------------------------
    //  Private data members
    //
    //  fSawErrors
    //      This is set if we get any errors, and is queryable via a getter
    //      method. Its used by the main code to suppress output if there are
    //      errors.
    // -----------------------------------------------------------------------
    bool fSawErrors {false};
};


class DOMPrintFilter: public DOMLSSerializerFilter
{
public:
    /** @name Constructors */
    explicit DOMPrintFilter(ShowType whatToShow = DOMNodeFilter::SHOW_ALL);
    //@{

    /** @name Destructors */
    ~DOMPrintFilter() override = default;
    //@{

    /** @ interface from DOMWriterFilter */
    FilterAction acceptNode(const XERCES_CPP_NAMESPACE_QUALIFIER DOMNode* node) const override;
    //@{

    ShowType getWhatToShow() const override
    {
        return fWhatToShow;
    }

    // unimplemented copy ctor and assignment operator
    DOMPrintFilter(const DOMPrintFilter&) = delete;
    DOMPrintFilter(DOMPrintFilter&&) = delete;
    DOMPrintFilter& operator=(const DOMPrintFilter&) = delete;
    DOMPrintFilter& operator=(DOMPrintFilter&&) = delete;

    ShowType fWhatToShow;
};

class DOMPrintErrorHandler: public DOMErrorHandler
{
public:
    DOMPrintErrorHandler() = default;
    ~DOMPrintErrorHandler() override = default;

    /** @name The error handler interface */
    bool handleError(const DOMError& domError) override;
    void resetErrors()
    {}

    /* Unimplemented constructors and operators */
    DOMPrintErrorHandler(const DOMPrintErrorHandler&) = delete;
    DOMPrintErrorHandler(DOMPrintErrorHandler&&) = delete;
    void operator=(const DOMPrintErrorHandler&) = delete;
    void operator=(DOMPrintErrorHandler&&) = delete;
};


inline bool DOMTreeErrorReporter::getSawErrors() const
{
    return fSawErrors;
}

//**************************************************************************
//**************************************************************************
// Session-only parameters (ParameterSessionOnly.h)
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

namespace
{

struct SessionOnlyEntry
{
    std::vector<std::string> groups;  // below the root group
    std::string type;                 // the element: FCInt and the rest
    std::string name;
};

std::mutex& sessionOnlyLock()
{
    static std::mutex lock;
    return lock;
}

std::vector<SessionOnlyEntry>& sessionOnlyEntries()
{
    static std::vector<SessionOnlyEntry> entries;
    return entries;
}

// Every manager alive, so that a registration made after a file was loaded
// (a module's library loaded later) still takes the value out of it
std::set<ParameterManager*>& liveManagers()
{
    static std::set<ParameterManager*> managers;
    return managers;
}

SessionOnlyEntry makeSessionOnlyEntry(const char* path, const char* type, const char* name)
{
    SessionOnlyEntry entry;
    std::string p(path ? path : "");
    auto colon = p.find(':');
    if (colon != std::string::npos) {
        p.erase(0, colon + 1);
    }
    boost::split(entry.groups, p, boost::is_any_of("/"));
    entry.groups.erase(std::remove(entry.groups.begin(), entry.groups.end(), std::string()),
                       entry.groups.end());
    entry.type = type ? type : "";
    entry.name = name ? name : "";
    return entry;
}

bool sameEntry(const SessionOnlyEntry& a, const SessionOnlyEntry& b)
{
    return a.groups == b.groups && a.type == b.type && a.name == b.name;
}

// The Name attribute of an element, as UTF-8
std::string elementName(const DOMNode* node)
{
    if (!node || node->getNodeType() != DOMNode::ELEMENT_NODE) {
        return {};
    }
    const XMLCh* attr =
        static_cast<const DOMElement*>(node)->getAttribute(XStr("Name").unicodeForm());
    return attr ? StrX(attr).c_str() : std::string();
}

bool hasTag(const DOMNode* node, const char* tag)
{
    return node && node->getNodeType() == DOMNode::ELEMENT_NODE
        && XMLString::compareString(node->getNodeName(), XStr(tag).unicodeForm()) == 0;
}

// The direct child element of a tag and a name, or null
DOMElement* childElement(DOMElement* parent, const char* tag, const std::string& name)
{
    for (DOMNode* child = parent ? parent->getFirstChild() : nullptr; child;
         child = child->getNextSibling()) {
        if (hasTag(child, tag) && elementName(child) == name) {
            return static_cast<DOMElement*>(child);
        }
    }
    return nullptr;
}

// Takes every session-only parameter out of the tree under a manager's root
// group, without telling anyone: the file a manager loads is not a change of
// its parameters, as far as an observer is concerned. With a prefix the tree
// stands for the group of that path -- a file exported from it, or one to be
// imported into it -- and what is below that group is taken.
void removeSessionOnlyElements(DOMElement* rootGroup, const std::vector<std::string>& prefix = {})
{
    std::vector<SessionOnlyEntry> entries;
    {
        std::lock_guard<std::mutex> guard(sessionOnlyLock());
        entries = sessionOnlyEntries();
    }
    for (const auto& entry : entries) {
        if (entry.groups.size() < prefix.size()
            || !std::equal(prefix.begin(), prefix.end(), entry.groups.begin())) {
            continue;
        }
        DOMElement* group = rootGroup;
        for (auto it = entry.groups.begin() + long(prefix.size()); it != entry.groups.end(); ++it) {
            const std::string& name = *it;
            group = childElement(group, "FCParamGroup", name);
            if (!group) {
                break;
            }
        }
        if (!group) {
            continue;
        }
        while (DOMElement* elem = childElement(group, entry.type.c_str(), entry.name)) {
            group->removeChild(elem)->release();
        }
    }
}

// The path of a group as removeSessionOnlyElements() takes a prefix
std::vector<std::string> groupPathOf(const std::string& path)
{
    std::vector<std::string> res;
    boost::split(res, path, boost::is_any_of("/"));
    res.erase(std::remove(res.begin(), res.end(), std::string()), res.end());
    return res;
}

// Whether a parameter element of a document is a session-only one: its
// type and name, and the names of the groups above it up to the root group
bool isSessionOnlyElement(const DOMNode* node)
{
    if (!node || node->getNodeType() != DOMNode::ELEMENT_NODE || hasTag(node, "FCParamGroup")
        || hasTag(node, "FCParameters")) {
        return false;
    }
    std::lock_guard<std::mutex> guard(sessionOnlyLock());
    const auto& entries = sessionOnlyEntries();
    if (entries.empty()) {
        return false;
    }
    const std::string type = StrX(node->getNodeName()).c_str();
    const std::string name = elementName(node);
    for (const auto& entry : entries) {
        if (entry.type != type || entry.name != name) {
            continue;
        }
        const DOMNode* group = node->getParentNode();
        auto it = entry.groups.rbegin();
        for (; it != entry.groups.rend(); ++it) {
            if (!hasTag(group, "FCParamGroup") || elementName(group) != *it) {
                break;
            }
            group = group->getParentNode();
        }
        // and what is left above is the root group itself
        if (it == entry.groups.rend() && hasTag(group, "FCParamGroup")
            && elementName(group) == "Root" && hasTag(group->getParentNode(), "FCParameters")) {
            return true;
        }
    }
    return false;
}

}  // namespace

void Base::registerSessionOnlyParameter(const char* path, const char* type, const char* name)
{
    SessionOnlyEntry entry = makeSessionOnlyEntry(path, type, name);
    if (entry.type.empty() || entry.name.empty()) {
        return;
    }
    std::vector<ParameterManager*> managers;
    {
        std::lock_guard<std::mutex> guard(sessionOnlyLock());
        auto& entries = sessionOnlyEntries();
        for (const auto& e : entries) {
            if (sameEntry(e, entry)) {
                return;
            }
        }
        entries.push_back(entry);
        managers.assign(liveManagers().begin(), liveManagers().end());
    }
    // Out of a file loaded before this registration, through the group as
    // any removal (its observers are told)
    for (ParameterManager* manager : managers) {
        // The manager by plain pointer: a handle to it would delete one made
        // on the stack, whose count is 0
        ParameterGrp* group = manager;
        ParameterGrp::handle held;
        for (const auto& g : entry.groups) {
            if (!group->HasGroup(g.c_str())) {
                group = nullptr;
                break;
            }
            held = group->GetGroup(g.c_str());
            group = held;
        }
        if (!group) {
            continue;
        }
        if (entry.type == "FCBool") {
            group->RemoveBool(entry.name.c_str());
        }
        else if (entry.type == "FCInt") {
            group->RemoveInt(entry.name.c_str());
        }
        else if (entry.type == "FCUInt") {
            group->RemoveUnsigned(entry.name.c_str());
        }
        else if (entry.type == "FCFloat") {
            group->RemoveFloat(entry.name.c_str());
        }
        else if (entry.type == "FCText") {
            group->RemoveASCII(entry.name.c_str());
        }
    }
}

bool Base::isSessionOnlyParameter(const char* path, const char* type, const char* name)
{
    SessionOnlyEntry entry = makeSessionOnlyEntry(path, type, name);
    std::lock_guard<std::mutex> guard(sessionOnlyLock());
    for (const auto& e : sessionOnlyEntries()) {
        if (sameEntry(e, entry)) {
            return true;
        }
    }
    return false;
}

//**************************************************************************
//**************************************************************************
// ParameterLock
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

static std::map<const ParameterGrp*, std::map<std::string, int>> _ParamLock;

ParameterLock::ParameterLock(ParameterGrp::handle _handle, const std::vector<std::string>& _names)
    : handle(_handle)
    , names(_names)
{
    if (names.empty()) {
        names.push_back("*");
    }
    auto& pnames = _ParamLock[handle];
    for (auto& name : names) {
        ++pnames[name];
    }
}

ParameterLock::~ParameterLock()
{
    auto it = _ParamLock.find(handle);
    if (it != _ParamLock.end()) {
        auto& pnames = it->second;
        for (auto& name : names) {
            auto itName = pnames.find(name);
            if (itName != pnames.end() && --itName->second == 0) {
                pnames.erase(itName);
            }
        }
        if (pnames.empty()) {
            _ParamLock.erase(it);
        }
    }
}

//**************************************************************************
//**************************************************************************
// ParameterManager
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++


//**************************************************************************
// Construction/Destruction


/** Default construction
 */
ParameterGrp::ParameterGrp(XERCES_CPP_NAMESPACE_QUALIFIER DOMElement* GroupNode,
                           const char* sName,
                           ParameterGrp* Parent)
    : Base::Handled()
    , Subject<const char*>()
    , _pGroupNode(GroupNode)
    , _Parent(Parent)
{
    if (sName) {
        _cName = sName;
    }
    if (_Parent) {
        _Manager = _Parent->_Manager;
    }
}


/** Destruction
 * complete destruction of the object
 */
ParameterGrp::~ParameterGrp()
{
    assert(_ObserverSet.empty());
    for (auto& v : _GroupMap) {
        v.second->_Parent = nullptr;
        v.second->_Manager = nullptr;
    }
    if (_Detached && _pGroupNode) {
        _pGroupNode->release();
    }
}

//**************************************************************************
// Access methods

void ParameterGrp::copyTo(Base::Reference<ParameterGrp> Grp)
{
    if (Grp == this) {
        return;
    }

    // delete previous content
    Grp->Clear(true);

    // copy all
    insertTo(Grp);
}

void ParameterGrp::insertTo(Base::Reference<ParameterGrp> Grp)
{
    if (Grp == this) {
        return;
    }

    // copy group
    std::vector<Base::Reference<ParameterGrp>> Grps = GetGroups();
    std::vector<Base::Reference<ParameterGrp>>::iterator It1;
    for (It1 = Grps.begin(); It1 != Grps.end(); ++It1) {
        (*It1)->insertTo(Grp->GetGroup((*It1)->GetGroupName()));
    }

    // copy strings
    std::vector<std::pair<std::string, std::string>> StringMap = GetASCIIMap();
    std::vector<std::pair<std::string, std::string>>::iterator It2;
    for (It2 = StringMap.begin(); It2 != StringMap.end(); ++It2) {
        Grp->SetASCII(It2->first.c_str(), It2->second.c_str());
    }

    // copy bool
    std::vector<std::pair<std::string, bool>> BoolMap = GetBoolMap();
    std::vector<std::pair<std::string, bool>>::iterator It3;
    for (It3 = BoolMap.begin(); It3 != BoolMap.end(); ++It3) {
        Grp->SetBool(It3->first.c_str(), It3->second);
    }

    // copy int
    std::vector<std::pair<std::string, long>> IntMap = GetIntMap();
    std::vector<std::pair<std::string, long>>::iterator It4;
    for (It4 = IntMap.begin(); It4 != IntMap.end(); ++It4) {
        Grp->SetInt(It4->first.c_str(), It4->second);
    }

    // copy float
    std::vector<std::pair<std::string, double>> FloatMap = GetFloatMap();
    std::vector<std::pair<std::string, double>>::iterator It5;
    for (It5 = FloatMap.begin(); It5 != FloatMap.end(); ++It5) {
        Grp->SetFloat(It5->first.c_str(), It5->second);
    }

    // copy uint
    std::vector<std::pair<std::string, unsigned long>> UIntMap = GetUnsignedMap();
    std::vector<std::pair<std::string, unsigned long>>::iterator It6;
    for (It6 = UIntMap.begin(); It6 != UIntMap.end(); ++It6) {
        Grp->SetUnsigned(It6->first.c_str(), It6->second);
    }
}

void ParameterGrp::exportTo(const char* FileName)
{
    auto Mngr = ParameterManager::Create();

    Mngr->CreateDocument();

    // copy all into the new document
    insertTo(Base::Reference<ParameterGrp>(Mngr));

    // A session-only parameter below this group sits higher up in the
    // export, where the save's own filter does not look for it
    if (this != _Manager) {
        removeSessionOnlyElements(static_cast<ParameterGrp*>(Mngr)->_pGroupNode,
                                  groupPathOf(GetPath()));
    }

    Mngr->SaveDocument(FileName);
}

void ParameterGrp::importFrom(const char* FileName)
{
    auto Mngr = ParameterManager::Create();

    if (Mngr->LoadDocument(FileName) != 1) {
        THROWM(FileException, "ParameterGrp::import() cannot load document", FileName);
    }

    // The file stands for this group: a session-only parameter below it
    // does not come in with it (the load took those of a whole file)
    if (this != _Manager) {
        removeSessionOnlyElements(static_cast<ParameterGrp*>(Mngr)->_pGroupNode,
                                  groupPathOf(GetPath()));
    }

    Mngr->copyTo(Base::Reference<ParameterGrp>(this));
}

void ParameterGrp::insert(const char* FileName)
{
    auto Mngr = ParameterManager::Create();

    if (Mngr->LoadDocument(FileName) != 1) {
        THROWM(FileException, "ParameterGrp::import() cannot load document", FileName);
    }

    // The file stands for this group: a session-only parameter below it
    // does not come in with it (the load took those of a whole file)
    if (this != _Manager) {
        removeSessionOnlyElements(static_cast<ParameterGrp*>(Mngr)->_pGroupNode,
                                  groupPathOf(GetPath()));
    }

    Mngr->insertTo(Base::Reference<ParameterGrp>(this));
}

void ParameterGrp::revert(const char* FileName)
{
    auto Mngr = ParameterManager::Create();

    if (Mngr->LoadDocument(FileName) != 1) {
        THROWM(FileException, "ParameterGrp::revert() cannot load document", FileName);
    }

    revert(Base::Reference<ParameterGrp>(Mngr));
}

void ParameterGrp::revert(Base::Reference<ParameterGrp> Grp)
{
    if (Grp == this) {
        return;
    }

    for (auto& grp : Grp->GetGroups()) {
        if (HasGroup(grp->GetGroupName())) {
            GetGroup(grp->GetGroupName())->revert(grp);
        }
    }

    for (const auto& v : Grp->GetASCIIMap()) {
        if (GetASCII(v.first.c_str(), v.second.c_str()) == v.second) {
            RemoveASCII(v.first.c_str());
        }
    }

    for (const auto& v : Grp->GetBoolMap()) {
        if (GetBool(v.first.c_str(), v.second) == v.second) {
            RemoveBool(v.first.c_str());
        }
    }

    for (const auto& v : Grp->GetIntMap()) {
        if (GetInt(v.first.c_str(), v.second) == v.second) {
            RemoveInt(v.first.c_str());
        }
    }

    for (const auto& v : Grp->GetUnsignedMap()) {
        if (GetUnsigned(v.first.c_str(), v.second) == v.second) {
            RemoveUnsigned(v.first.c_str());
        }
    }

    for (const auto& v : Grp->GetFloatMap()) {
        if (GetFloat(v.first.c_str(), v.second) == v.second) {
            RemoveFloat(v.first.c_str());
        }
    }

    for (const auto& v : Grp->GetFloatMap()) {
        if (GetFloat(v.first.c_str(), v.second) == v.second) {
            RemoveFloat(v.first.c_str());
        }
    }
}


Base::Reference<ParameterGrp> ParameterGrp::GetGroup(const char* Name)
{
    if (!Name) {
        THROWM(Base::ValueError, "Empty group name");
    }
    // The whole path, so what is said names the group asked for, not its
    // first step (ParameterWorkerScope)
    if (ParameterWorkerScope::everSet.load(std::memory_order_relaxed)) {
        ParameterWorkerScope::check(this, Name, false);
    }

    Base::Reference<ParameterGrp> hGrp = this;
    std::vector<std::string> tokens;
    boost::split(tokens, Name, boost::is_any_of("/"));
    for (auto& token : tokens) {
        boost::trim(token);
        if (token.empty()) {
            continue;
        }
        hGrp = hGrp->_GetGroup(token.c_str());
        if (!hGrp) {
            // The group is clearing. Return some dummy group to avoid caller
            // crashing for backward compatibility.
            hGrp = new ParameterGrp();
            hGrp->_cName = Name;
            break;
        }
    }
    if (hGrp == this) {
        // the name held no group at all -- empty, or nothing but separators.
        // Handing back the group we started from makes that read as success.
        THROWM(Base::ValueError, "Empty group name");
    }
    return hGrp;
}

XERCES_CPP_NAMESPACE_QUALIFIER DOMElement*
ParameterGrp::CreateElement(XERCES_CPP_NAMESPACE_QUALIFIER DOMElement* Start,
                            const char* Type,
                            const char* Name)
{
    if (XMLString::compareString(Start->getNodeName(), XStr("FCParamGroup").unicodeForm()) != 0
        && XMLString::compareString(Start->getNodeName(), XStr("FCParameters").unicodeForm())
            != 0) {
        Base::Console().Warning("CreateElement: %s cannot have the element %s of type %s\n",
                                StrX(Start->getNodeName()).c_str(),
                                Name,
                                Type);
        return nullptr;
    }

    if (_Detached && _Parent) {
        // re-attach the group
        _Parent->_GetGroup(_cName.c_str());
    }

    XERCES_CPP_NAMESPACE_QUALIFIER DOMDocument* pDocument = Start->getOwnerDocument();

    auto pcElem = pDocument->createElement(XStr(Type).unicodeForm());
    pcElem->setAttribute(XStr("Name").unicodeForm(), XStr(Name).unicodeForm());
    Start->appendChild(pcElem);
    if (Start == _pGroupNode) {
        _IndexInsert(Type, Name, pcElem);
    }

    return pcElem;
}

Base::Reference<ParameterGrp> ParameterGrp::_GetGroup(const char* Name)
{
    Base::Reference<ParameterGrp> rParamGrp;
    if (!_pGroupNode) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Adding group " << Name << " in an orphan group " << _cName);
        }
        return rParamGrp;
    }
    if (_Clearing) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Adding group " << Name << " while clearing " << GetPath());
        }
        return rParamGrp;
    }

    DOMElement* pcTemp {};

    // search if Group node already there
    pcTemp = FindElement(_pGroupNode, "FCParamGroup", Name);

    // already created?
    if (!(rParamGrp = _GroupMap[Name]).isValid()) {
        if (!pcTemp) {
            pcTemp = CreateElement(_pGroupNode, "FCParamGroup", Name);
        }
        // create and register handle
        rParamGrp = Base::Reference<ParameterGrp>(new ParameterGrp(pcTemp, Name, this));
        _GroupMap[Name] = rParamGrp;
    }
    else if (!pcTemp) {
        _pGroupNode->appendChild(rParamGrp->_pGroupNode);
        _IndexInvalidate();  // a child arrived without going through CreateElement
        rParamGrp->_Detached = false;
        if (this->_Detached && this->_Parent) {
            // Re-attach the group. Note that this may fail if the parent is
            // clearing. That's why we check this->_Detached below.
            this->_Parent->_GetGroup(_cName.c_str());
        }
    }

    if (!pcTemp && !this->_Detached) {
        _Notify(ParamType::FCGroup, Name, Name);
    }

    return rParamGrp;
}

std::string ParameterGrp::GetPath() const
{
    std::string path;
    if (_Parent && _Parent != _Manager) {
        path = _Parent->GetPath();
    }
    if (!path.empty() && !_cName.empty()) {
        path += "/";
    }
    path += _cName;
    return path;
}

std::vector<Base::Reference<ParameterGrp>> ParameterGrp::GetGroups()
{
    Base::Reference<ParameterGrp> rParamGrp;
    std::vector<Base::Reference<ParameterGrp>> vrParamGrp;

    if (!_pGroupNode) {
        return vrParamGrp;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCParamGroup");
    while (pcTemp) {
        Name =
            StrX(pcTemp->getAttributes()->getNamedItem(XStr("Name").unicodeForm())->getNodeValue())
                .c_str();
        // already created?
        if (!(rParamGrp = _GroupMap[Name]).isValid()) {
            rParamGrp = Base::Reference<ParameterGrp>(new ParameterGrp(pcTemp, Name.c_str(), this));
            _GroupMap[Name] = rParamGrp;
        }
        vrParamGrp.push_back(rParamGrp);
        // go to next
        pcTemp = FindNextElement(pcTemp, "FCParamGroup");
    }

    return vrParamGrp;
}

/// test if this group is empty
bool ParameterGrp::IsEmpty() const
{
    if (_pGroupNode && _pGroupNode->getFirstChild()) {
        return false;
    }

    return true;
}

/// test if a special sub group is in this group
bool ParameterGrp::HasGroup(const char* Name) const
{
    if (_GroupMap.find(Name) != _GroupMap.end()) {
        return true;
    }

    if (_pGroupNode && FindElement(_pGroupNode, "FCParamGroup", Name) != nullptr) {
        return true;
    }

    return false;
}

const char* ParameterGrp::TypeName(ParamType Type)
{
    switch (Type) {
        case ParamType::FCBool:
            return "FCBool";
        case ParamType::FCInt:
            return "FCInt";
        case ParamType::FCUInt:
            return "FCUInt";
        case ParamType::FCText:
            return "FCText";
        case ParamType::FCFloat:
            return "FCFloat";
        case ParamType::FCGroup:
            return "FCParamGroup";
        default:
            return nullptr;
    }
}

ParameterGrp::ParamType ParameterGrp::TypeValue(const char* Name)
{
    if (Name) {
        if (boost::equals(Name, "FCBool")) {
            return ParamType::FCBool;
        }
        if (boost::equals(Name, "FCInt")) {
            return ParamType::FCInt;
        }
        if (boost::equals(Name, "FCUInt")) {
            return ParamType::FCUInt;
        }
        if (boost::equals(Name, "FCText")) {
            return ParamType::FCText;
        }
        if (boost::equals(Name, "FCFloat")) {
            return ParamType::FCFloat;
        }
        if (boost::equals(Name, "FCParamGroup")) {
            return ParamType::FCGroup;
        }
    }
    return ParamType::FCInvalid;
}

void ParameterGrp::SetAttribute(ParamType Type, const char* Name, const char* Value)
{
    switch (Type) {
        case ParamType::FCBool:
        case ParamType::FCInt:
        case ParamType::FCUInt:
        case ParamType::FCFloat:
            return _SetAttribute(Type, Name, Value);
        case ParamType::FCText:
            return SetASCII(Name, Value);
        case ParamType::FCGroup:
            RenameGrp(Name, Value);
            break;
        default:
            break;
    }
}

void ParameterGrp::RemoveAttribute(ParamType Type, const char* Name)
{
    switch (Type) {
        case ParamType::FCBool:
            return RemoveBool(Name);
        case ParamType::FCInt:
            return RemoveInt(Name);
        case ParamType::FCUInt:
            return RemoveUnsigned(Name);
        case ParamType::FCText:
            return RemoveASCII(Name);
        case ParamType::FCFloat:
            return RemoveFloat(Name);
        case ParamType::FCGroup:
            return RemoveGrp(Name);
        default:
            break;
    }
}

const char* ParameterGrp::GetAttribute(ParamType Type,
                                       const char* Name,
                                       std::string& Value,
                                       const char* Default) const
{
    if (!_pGroupNode) {
        return Default;
    }

    const char* T = TypeName(Type);
    if (!T) {
        return Default;
    }

    DOMElement* pcElem = FindElement(_pGroupNode, T, Name);
    if (!pcElem) {
        return Default;
    }

    if (Type == ParamType::FCText) {
        Value = GetASCII(Name, Default);
    }
    else if (Type != ParamType::FCGroup) {
        Value = StrX(pcElem->getAttribute(XStr("Value").unicodeForm())).c_str();
    }
    return Value.c_str();
}

std::vector<std::pair<std::string, std::string>>
ParameterGrp::GetAttributeMap(ParamType Type, const char* sFilter) const
{
    std::vector<std::pair<std::string, std::string>> res;
    if (!_pGroupNode) {
        return res;
    }

    const char* T = TypeName(Type);
    if (!T) {
        return res;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, T);
    while (pcTemp) {
        Name = StrX(static_cast<DOMElement*>(pcTemp)
                        ->getAttributes()
                        ->getNamedItem(XStr("Name").unicodeForm())
                        ->getNodeValue())
                   .c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            if (Type == ParamType::FCGroup) {
                res.emplace_back(Name, std::string());
            }
            else {
                res.emplace_back(Name,
                                 StrX(static_cast<DOMElement*>(pcTemp)->getAttribute(
                                          XStr("Value").unicodeForm()))
                                     .c_str());
            }
        }
        pcTemp = FindNextElement(pcTemp, T);
    }
    return res;
}

void ParameterGrp::_Notify(ParamType Type, const char* Name, const char* Value)
{
    if (_Manager) {
        _Manager->signalParamChanged(this, Type, Name, Value);
    }
}

void ParameterGrp::_SetAttribute(ParamType T, const char* Name, const char* Value)
{
    const char* Type = TypeName(T);
    if (!Type) {
        return;
    }
    if (!_pGroupNode) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Setting attribute " << Type << ":" << Name << " in an orphan group "
                                         << _cName);
        }
        return;
    }
    if (_Clearing) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Adding attribute " << Type << ":" << Name << " while clearing " << GetPath());
        }
        return;
    }

    // find or create the Element
    DOMElement* pcElem = FindOrCreateElement(_pGroupNode, Type, Name);
    if (pcElem) {
        XStr attr("Value");
        // set the value only if different
        if (strcmp(StrX(pcElem->getAttribute(attr.unicodeForm())).c_str(), Value) != 0) {
            pcElem->setAttribute(attr.unicodeForm(), XStr(Value).unicodeForm());
            // trigger observer
            _Notify(T, Name, Value);
        }
        // For backward compatibility, old observer gets notified regardless of
        // value changes or not.
        Notify(Name);
    }
}

bool ParameterGrp::GetBool(const char* Name, bool bPreset) const
{
    if (!_pGroupNode) {
        return bPreset;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCBool", Name);
    // if not return preset
    if (!pcElem) {
        return bPreset;
    }

    // if yes check the value and return
    return (strcmp(StrX(pcElem->getAttribute(XStr("Value").unicodeForm())).c_str(), "1") == 0);
}

void ParameterGrp::SetBool(const char* Name, bool bValue)
{
    _SetAttribute(ParamType::FCBool, Name, bValue ? "1" : "0");
}

std::vector<bool> ParameterGrp::GetBools(const char* sFilter) const
{
    std::vector<bool> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCBool");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            if (strcmp(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str(), "1") != 0) {
                vrValues.push_back(false);
            }
            else {
                vrValues.push_back(true);
            }
        }
        pcTemp = FindNextElement(pcTemp, "FCBool");
    }

    return vrValues;
}

std::vector<std::pair<std::string, bool>> ParameterGrp::GetBoolMap(const char* sFilter) const
{
    std::vector<std::pair<std::string, bool>> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCBool");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            if (strcmp(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str(), "1") != 0) {
                vrValues.emplace_back(Name, false);
            }
            else {
                vrValues.emplace_back(Name, true);
            }
        }
        pcTemp = FindNextElement(pcTemp, "FCBool");
    }

    return vrValues;
}

long ParameterGrp::GetInt(const char* Name, long lPreset) const
{
    if (!_pGroupNode) {
        return lPreset;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCInt", Name);
    // if not return preset
    if (!pcElem) {
        return lPreset;
    }
    // if yes check the value and return
    return atol(StrX(pcElem->getAttribute(XStr("Value").unicodeForm())).c_str());
}

void ParameterGrp::SetInt(const char* Name, long lValue)
{
    char cBuf[256];
    sprintf(cBuf, "%li", lValue);
    _SetAttribute(ParamType::FCInt, Name, cBuf);
}

std::vector<long> ParameterGrp::GetInts(const char* sFilter) const
{
    std::vector<long> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCInt");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.push_back(
                atol(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str()));
        }
        pcTemp = FindNextElement(pcTemp, "FCInt");
    }

    return vrValues;
}

std::vector<std::pair<std::string, long>> ParameterGrp::GetIntMap(const char* sFilter) const
{
    std::vector<std::pair<std::string, long>> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCInt");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.emplace_back(
                Name,
                (atol(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str())));
        }
        pcTemp = FindNextElement(pcTemp, "FCInt");
    }

    return vrValues;
}

unsigned long ParameterGrp::GetUnsigned(const char* Name, unsigned long lPreset) const
{
    if (!_pGroupNode) {
        return lPreset;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCUInt", Name);
    // if not return preset
    if (!pcElem) {
        return lPreset;
    }
    // if yes check the value and return
    return strtoul(StrX(pcElem->getAttribute(XStr("Value").unicodeForm())).c_str(), nullptr, 10);
}

void ParameterGrp::SetUnsigned(const char* Name, unsigned long lValue)
{
    char cBuf[256];
    sprintf(cBuf, "%lu", lValue);
    _SetAttribute(ParamType::FCUInt, Name, cBuf);
}

std::vector<unsigned long> ParameterGrp::GetUnsigneds(const char* sFilter) const
{
    std::vector<unsigned long> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCUInt");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.push_back(
                strtoul(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str(),
                        nullptr,
                        10));
        }
        pcTemp = FindNextElement(pcTemp, "FCUInt");
    }

    return vrValues;
}

std::vector<std::pair<std::string, unsigned long>>
ParameterGrp::GetUnsignedMap(const char* sFilter) const
{
    std::vector<std::pair<std::string, unsigned long>> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCUInt");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.emplace_back(
                Name,
                (strtoul(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str(),
                         nullptr,
                         10)));
        }
        pcTemp = FindNextElement(pcTemp, "FCUInt");
    }

    return vrValues;
}

namespace
{
// Until register 1558 a number was written with the decimal separator of the locale the
// process had, which a script can set. "2,750000000000" is no other number than that.
double floatOf(const char* text)
{
    const char* const digits = "0123456789";
    const char* const start = *text == '-' ? text + 1 : text;
    const std::size_t before = std::strspn(start, digits);
    if (before > 0 && start[before] == ',') {
        const char* const after = start + before + 1;
        if (*after && after[std::strspn(after, digits)] == 0) {
            std::string number(text);
            number[static_cast<std::size_t>(start - text) + before] = '.';
            return Base::StringUtils::toDouble(number.c_str());
        }
    }
    return Base::StringUtils::toDouble(text);
}
}  // namespace

double ParameterGrp::GetFloat(const char* Name, double dPreset) const
{
    if (!_pGroupNode) {
        return dPreset;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCFloat", Name);
    // if not return preset
    if (!pcElem) {
        return dPreset;
    }
    // if yes check the value and return
    return floatOf(StrX(pcElem->getAttribute(XStr("Value").unicodeForm())).c_str());
}

void ParameterGrp::SetFloat(const char* Name, double dValue)
{
    // 12 digits, not 6, for values < 1.0e-6
    const std::string text = Base::StringUtils::printDouble('f', 12, dValue);
    _SetAttribute(ParamType::FCFloat, Name, text.c_str());
}

std::vector<double> ParameterGrp::GetFloats(const char* sFilter) const
{
    std::vector<double> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCFloat");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.push_back(
                floatOf(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str()));
        }
        pcTemp = FindNextElement(pcTemp, "FCFloat");
    }

    return vrValues;
}

std::vector<std::pair<std::string, double>> ParameterGrp::GetFloatMap(const char* sFilter) const
{
    std::vector<std::pair<std::string, double>> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCFloat");
    while (pcTemp) {
        Name = StrX(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            vrValues.emplace_back(
                Name,
                (floatOf(StrX(pcTemp->getAttribute(XStr("Value").unicodeForm())).c_str())));
        }
        pcTemp = FindNextElement(pcTemp, "FCFloat");
    }

    return vrValues;
}


void ParameterGrp::SetASCII(const char* Name, const char* sValue)
{
    if (!_pGroupNode) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Setting attribute "
                    << "FCText:" << Name << " in an orphan group " << _cName);
        }
        return;
    }
    if (_Clearing) {
        if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
            FC_WARN("Adding attribute "
                    << "FCText:" << Name << " while clearing " << GetPath());
        }
        return;
    }

    // A pasted text may have characters that no XML has room for: a save throws at one,
    // and none of the settings is written (register 1610)
    // None at all, as a macro with no picture gives, is an empty one.
    const std::string fitting = fittingXml(sValue ? sValue : "");
    sValue = fitting.c_str();

    bool isNew = false;
    DOMElement* pcElem = FindElement(_pGroupNode, "FCText", Name);
    if (!pcElem) {
        pcElem = CreateElement(_pGroupNode, "FCText", Name);
        isNew = true;
    }
    if (pcElem) {
        // and set the value
        DOMNode* pcElem2 = pcElem->getFirstChild();
        if (!pcElem2) {
            XERCES_CPP_NAMESPACE_QUALIFIER DOMDocument* pDocument = _pGroupNode->getOwnerDocument();
            DOMText* pText = pDocument->createTextNode(XUTF8Str(sValue).unicodeForm());
            pcElem->appendChild(pText);
            if (isNew || sValue[0] != 0) {
                _Notify(ParamType::FCText, Name, sValue);
            }
        }
        else if (strcmp(StrXUTF8(pcElem2->getNodeValue()).c_str(), sValue) != 0) {
            pcElem2->setNodeValue(XUTF8Str(sValue).unicodeForm());
            _Notify(ParamType::FCText, Name, sValue);
        }
        // trigger observer
        Notify(Name);
    }
}

std::string ParameterGrp::GetASCII(const char* Name, const char* pPreset) const
{
    if (!_pGroupNode) {
        return pPreset ? pPreset : "";
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCText", Name);
    // if not return preset
    if (!pcElem) {
        if (!pPreset) {
            return {};
        }
        return {pPreset};
    }
    // if yes check the value and return
    DOMNode* pcElem2 = pcElem->getFirstChild();
    if (pcElem2) {
        return {StrXUTF8(pcElem2->getNodeValue()).c_str()};
    }
    return {};
}

std::vector<std::string> ParameterGrp::GetASCIIs(const char* sFilter) const
{
    std::vector<std::string> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCText");
    while (pcTemp) {
        Name = StrXUTF8(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            // retrieve the text element
            DOMNode* pcElem2 = pcTemp->getFirstChild();
            if (pcElem2) {
                vrValues.emplace_back(StrXUTF8(pcElem2->getNodeValue()).c_str());
            }
            else {
                vrValues.emplace_back("");  // For a string, an empty value is possible and allowed
            }
        }
        pcTemp = FindNextElement(pcTemp, "FCText");
    }

    return vrValues;
}

std::vector<std::pair<std::string, std::string>>
ParameterGrp::GetASCIIMap(const char* sFilter) const
{
    std::vector<std::pair<std::string, std::string>> vrValues;
    if (!_pGroupNode) {
        return vrValues;
    }

    std::string Name;

    DOMElement* pcTemp = FindElement(_pGroupNode, "FCText");
    while (pcTemp) {
        Name = StrXUTF8(pcTemp->getAttribute(XStr("Name").unicodeForm())).c_str();
        // check on filter condition
        if (!sFilter || Name.find(sFilter) != std::string::npos) {
            // retrieve the text element
            DOMNode* pcElem2 = pcTemp->getFirstChild();
            if (pcElem2) {
                vrValues.emplace_back(Name, std::string(StrXUTF8(pcElem2->getNodeValue()).c_str()));
            }
            else {
                vrValues.emplace_back(
                    Name,
                    std::string());  // For a string, an empty value is possible and allowed
            }
        }
        pcTemp = FindNextElement(pcTemp, "FCText");
    }

    return vrValues;
}

//**************************************************************************
// Access methods

void ParameterGrp::RemoveASCII(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCText", Name);
    // if not return
    if (!pcElem) {
        return;
    }

    _IndexErase("FCText", Name);
    DOMNode* node = _pGroupNode->removeChild(pcElem);
    node->release();

    // trigger observer
    _Notify(ParamType::FCText, Name, nullptr);
    Notify(Name);
}

void ParameterGrp::RemoveBool(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCBool", Name);
    // if not return
    if (!pcElem) {
        return;
    }

    _IndexErase("FCBool", Name);
    DOMNode* node = _pGroupNode->removeChild(pcElem);
    node->release();

    // trigger observer
    _Notify(ParamType::FCBool, Name, nullptr);
    Notify(Name);
}


void ParameterGrp::RemoveFloat(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCFloat", Name);
    // if not return
    if (!pcElem) {
        return;
    }

    _IndexErase("FCFloat", Name);
    DOMNode* node = _pGroupNode->removeChild(pcElem);
    node->release();

    // trigger observer
    _Notify(ParamType::FCFloat, Name, nullptr);
    Notify(Name);
}

void ParameterGrp::RemoveInt(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCInt", Name);
    // if not return
    if (!pcElem) {
        return;
    }

    _IndexErase("FCInt", Name);
    DOMNode* node = _pGroupNode->removeChild(pcElem);
    node->release();

    // trigger observer
    _Notify(ParamType::FCInt, Name, nullptr);
    Notify(Name);
}

void ParameterGrp::RemoveUnsigned(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCUInt", Name);
    // if not return
    if (!pcElem) {
        return;
    }

    _IndexErase("FCUInt", Name);
    DOMNode* node = _pGroupNode->removeChild(pcElem);
    node->release();

    // trigger observer
    _Notify(ParamType::FCUInt, Name, nullptr);
    Notify(Name);
}

void ParameterGrp::RemoveGrp(const char* Name)
{
    if (!_pGroupNode) {
        return;
    }

    auto it = _GroupMap.find(Name);
    if (it == _GroupMap.end()) {
        return;
    }

    // If this or any of its children is referenced by an observer we do not
    // delete the handle, just in case the group is later added again, or else
    // those existing observer won't get any notification. BUT, we DO delete
    // the underlying xml elements, so that we don't save the empty group
    // later.
    it->second->Clear(false);
    if (!it->second->_Detached) {
        it->second->_Detached = true;
        _IndexErase("FCParamGroup", Name);
        _pGroupNode->removeChild(it->second->_pGroupNode);
    }
    if (it->second->ShouldRemove()) {
        it->second->_Parent = nullptr;
        it->second->_Manager = nullptr;
        _GroupMap.erase(it);
    }

    // trigger observer
    Notify(Name);
}

bool ParameterGrp::RenameGrp(const char* OldName, const char* NewName)
{
    if (!_pGroupNode) {
        return false;
    }

    auto it = _GroupMap.find(OldName);
    if (it == _GroupMap.end()) {
        return false;
    }
    auto jt = _GroupMap.find(NewName);
    if (jt != _GroupMap.end()) {
        return false;
    }

    // rename group handle
    _GroupMap[NewName] = _GroupMap[OldName];
    _GroupMap.erase(OldName);
    _GroupMap[NewName]->_cName = NewName;

    // check if Element in group
    DOMElement* pcElem = FindElement(_pGroupNode, "FCParamGroup", OldName);
    if (pcElem) {
        pcElem->setAttribute(XStr("Name").unicodeForm(), XStr(NewName).unicodeForm());
        _IndexErase("FCParamGroup", OldName);
        _IndexInsert("FCParamGroup", NewName, pcElem);
    }

    _Notify(ParamType::FCGroup, NewName, OldName);
    return true;
}

void ParameterGrp::Clear(bool notify)
{
    _IndexInvalidate();
    if (!_pGroupNode) {
        return;
    }

    Base::StateLocker guard(_Clearing);

    // early trigger notification of group removal when all its children
    // hierarchies are intact.
    _Notify(ParamType::FCGroup, nullptr, nullptr);

    // checking on references
    for (auto it = _GroupMap.begin(); it != _GroupMap.end();) {
        // If a group handle is referenced by some observer, then do not remove
        // it but clear it, so that any existing observer can still get
        // notification if the group is later on add back. We do remove the
        // underlying xml element from its parent so that we won't save this
        // empty group.
        it->second->Clear(notify);
        if (!it->second->_Detached) {
            it->second->_Detached = true;
            _pGroupNode->removeChild(it->second->_pGroupNode);
        }
        if (!it->second->ShouldRemove()) {
            ++it;
        }
        else {
            it->second->_Parent = nullptr;
            it->second->_Manager = nullptr;
            it = _GroupMap.erase(it);
        }
    }

    // Remove the rest of non-group nodes;
    std::vector<std::pair<ParamType, std::string>> params;
    for (DOMNode *child = _pGroupNode->getFirstChild(), *next = child; child != nullptr;
         child = next) {
        next = next->getNextSibling();
        ParamType type = TypeValue(StrX(child->getNodeName()).c_str());
        if (type != ParamType::FCInvalid && type != ParamType::FCGroup) {
            params.emplace_back(type,
                                StrX(child->getAttributes()
                                         ->getNamedItem(XStr("Name").unicodeForm())
                                         ->getNodeValue())
                                    .c_str());
        }
        DOMNode* node = _pGroupNode->removeChild(child);
        node->release();
    }
    // Whatever the index held is gone: an entry made during the clearing,
    // the subgroups' elements removed above, the children just released
    _IndexInvalidate();

    for (auto& v : params) {
        _Notify(v.first, v.second.c_str(), nullptr);
        if (notify) {
            Notify(v.second.c_str());
        }
    }

    // trigger observer
    Notify("");
}

//**************************************************************************
// Access methods

bool ParameterGrp::ShouldRemove() const
{
    if (this->getRefCount() > 1 || !_ObserverSet.empty()) {
        return false;
    }

    return std::all_of(_GroupMap.cbegin(), _GroupMap.cend(), [](const auto& it) {
        return it.second->ShouldRemove();
    });
}

std::string ParameterGrp::_IndexKey(const char* Type, const char* Name)
{
    std::string key(Type);
    key += '\0';  // a separator no element type or parameter name can contain
    key += Name;
    return key;
}

void ParameterGrp::_BuildIndex() const
{
    _Index.clear();
    _IndexValid = true;
    if (!_pGroupNode) {
        return;
    }
    for (DOMNode* child = _pGroupNode->getFirstChild(); child; child = child->getNextSibling()) {
        if (child->getNodeType() != DOMNode::ELEMENT_NODE) {
            continue;
        }
        DOMNode* attr = FindAttribute(child, "Name");
        if (!attr) {
            continue;
        }
        // A malformed file may name the same entry twice; FindElement() answers
        // with the first, so emplace (which keeps the first) has to be used.
        _Index.emplace(
            _IndexKey(StrX(child->getNodeName()).c_str(), StrX(attr->getNodeValue()).c_str()),
            static_cast<DOMElement*>(child));
    }
}

void ParameterGrp::_IndexInsert(const char* Type, const char* Name, DOMElement* Elem) const
{
    if (_IndexValid) {
        _Index.emplace(_IndexKey(Type, Name), Elem);
    }
}

void ParameterGrp::_IndexErase(const char* Type, const char* Name) const
{
    if (_IndexValid) {
        _Index.erase(_IndexKey(Type, Name));
    }
}

void ParameterGrp::_IndexInvalidate() const
{
    _IndexValid = false;
    _Index.clear();
}

XERCES_CPP_NAMESPACE_QUALIFIER DOMElement*
ParameterGrp::FindElement(XERCES_CPP_NAMESPACE_QUALIFIER DOMElement* Start,
                          const char* Type,
                          const char* Name) const
{
    if (ParameterWorkerScope::everSet.load(std::memory_order_relaxed)) {
        ParameterWorkerScope::check(this, Name ? Name : Type, false);
    }
    if (XMLString::compareString(Start->getNodeName(), XStr("FCParamGroup").unicodeForm()) != 0
        && XMLString::compareString(Start->getNodeName(), XStr("FCParameters").unicodeForm())
            != 0) {
        Base::Console().Warning("FindElement: %s cannot have the element %s of type %s\n",
                                StrX(Start->getNodeName()).c_str(),
                                Name,
                                Type);
        return nullptr;
    }
    // A named lookup of our own children is the hot one, and the only one the
    // index describes: Name == nullptr means "the first element of this type",
    // which is an order question a hash map cannot answer.
    //
    // Not built while the group clears: an observer told of a subgroup's
    // clearing may read this group, and an index built then holds children
    // Clear() is about to release -- every later read and write of those
    // names went to a freed node (558). The walk below answers meanwhile.
    if (Name && Start == _pGroupNode && (_IndexValid || !_Clearing)) {
        if (!_IndexValid) {
            _BuildIndex();
        }
        auto it = _Index.find(_IndexKey(Type, Name));
        return it == _Index.end() ? nullptr : it->second;
    }

    for (DOMNode* clChild = Start->getFirstChild(); clChild != nullptr;
         clChild = clChild->getNextSibling()) {
        if (clChild->getNodeType() == DOMNode::ELEMENT_NODE) {
            // the right node Type
            if (!strcmp(Type, StrX(clChild->getNodeName()).c_str())) {
                if (clChild->getAttributes()->getLength() > 0) {
                    if (Name) {
                        DOMNode* attr = FindAttribute(clChild, "Name");
                        if (attr && !strcmp(Name, StrX(attr->getNodeValue()).c_str())) {
                            return static_cast<DOMElement*>(clChild);
                        }
                    }
                    else {
                        return static_cast<DOMElement*>(clChild);
                    }
                }
            }
        }
    }
    return nullptr;
}

XERCES_CPP_NAMESPACE_QUALIFIER DOMElement*
ParameterGrp::FindNextElement(XERCES_CPP_NAMESPACE_QUALIFIER DOMNode* Prev, const char* Type) const
{
    DOMNode* clChild = Prev;
    if (!clChild) {
        return nullptr;
    }

    while ((clChild = clChild->getNextSibling()) != nullptr) {
        if (clChild->getNodeType() == DOMNode::ELEMENT_NODE) {
            // the right node Type
            if (!strcmp(Type, StrX(clChild->getNodeName()).c_str())) {
                return static_cast<DOMElement*>(clChild);
            }
        }
    }
    return nullptr;
}

XERCES_CPP_NAMESPACE_QUALIFIER DOMElement*
ParameterGrp::FindOrCreateElement(XERCES_CPP_NAMESPACE_QUALIFIER DOMElement* Start,
                                  const char* Type,
                                  const char* Name)
{
    if (ParameterWorkerScope::everSet.load(std::memory_order_relaxed)) {
        ParameterWorkerScope::check(this, Name, true);
    }
    auto it = _ParamLock.find(this);
    if (it != _ParamLock.end()) {
        if (it->second.count("*") || it->second.count(Name)) {
            FC_THROWM(Base::RuntimeError, "Parameter group " << _cName << " is locked");
        }
    }

    // first try to find it
    DOMElement* pcElem = FindElement(Start, Type, Name);
    if (pcElem) {
        return pcElem;
    }

    return CreateElement(Start, Type, Name);
}

XERCES_CPP_NAMESPACE_QUALIFIER DOMNode*
ParameterGrp::FindAttribute(XERCES_CPP_NAMESPACE_QUALIFIER DOMNode* Node, const char* Name) const
{
    DOMNamedNodeMap* attr = Node->getAttributes();
    if (attr) {
        return attr->getNamedItem(XStr(Name).unicodeForm());
    }
    return nullptr;
}

std::vector<std::pair<ParameterGrp::ParamType, std::string>>
ParameterGrp::GetParameterNames(const char* sFilter) const
{
    std::vector<std::pair<ParameterGrp::ParamType, std::string>> res;
    if (!_pGroupNode) {
        return res;
    }

    std::string Name;

    for (DOMNode* clChild = _pGroupNode->getFirstChild(); clChild != nullptr;
         clChild = clChild->getNextSibling()) {
        if (clChild->getNodeType() == DOMNode::ELEMENT_NODE) {
            StrX type(clChild->getNodeName());
            ParamType Type = TypeValue(type.c_str());
            if (Type != ParamType::FCInvalid && Type != ParamType::FCGroup) {
                if (clChild->getAttributes()->getLength() > 0) {
                    StrX name(clChild->getAttributes()
                                  ->getNamedItem(XStr("Name").unicodeForm())
                                  ->getNodeValue());
                    if (!sFilter || strstr(name.c_str(), sFilter)) {
                        res.emplace_back(Type, name.c_str());
                    }
                }
            }
        }
    }
    return res;
}

void ParameterGrp::NotifyAll()
{
    // get all ints and notify
    std::vector<std::pair<std::string, long>> IntMap = GetIntMap();
    for (const auto& it : IntMap) {
        Notify(it.first.c_str());
    }

    // get all booleans and notify
    std::vector<std::pair<std::string, bool>> BoolMap = GetBoolMap();
    for (const auto& it : BoolMap) {
        Notify(it.first.c_str());
    }

    // get all Floats and notify
    std::vector<std::pair<std::string, double>> FloatMap = GetFloatMap();
    for (const auto& it : FloatMap) {
        Notify(it.first.c_str());
    }

    // get all strings and notify
    std::vector<std::pair<std::string, std::string>> StringMap = GetASCIIMap();
    for (const auto& it : StringMap) {
        Notify(it.first.c_str());
    }

    // get all uints and notify
    std::vector<std::pair<std::string, unsigned long>> UIntMap = GetUnsignedMap();
    for (const auto& it : UIntMap) {
        Notify(it.first.c_str());
    }
}

bool ParameterGrp::_HeldOutside() const
{
    for (const auto& v : _GroupMap) {
        if (v.second.getRefCount() > 1 || v.second->_HeldOutside()) {
            return true;
        }
    }
    return false;
}

void ParameterGrp::_Reset()
{
    _IndexInvalidate();
    _pGroupNode = nullptr;
    for (auto& v : _GroupMap) {
        v.second->_Reset();
    }
}

//**************************************************************************
//**************************************************************************
// ParameterWorkerScope
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

std::atomic<bool> ParameterWorkerScope::everSet {false};

namespace
{
/// The launcher whose scope stands on this thread, or none
thread_local const char* workerScope = nullptr;
/// Set while check() reports: what it calls may read parameters too
thread_local bool inWorkerCheck = false;
std::mutex workerSeenMutex;
std::set<std::string> workerSeen;
}  // namespace

ParameterWorkerScope::ParameterWorkerScope(const char* who)
    : previous(workerScope)
{
    workerScope = who ? who : "a worker";
    everSet.store(true, std::memory_order_relaxed);
}

ParameterWorkerScope::~ParameterWorkerScope()
{
    workerScope = previous;
}

ParameterWorkerScope::Paused::Paused()
    : previous(workerScope)
{
    workerScope = nullptr;
}

ParameterWorkerScope::Paused::~Paused()
{
    workerScope = previous;
}

std::vector<std::string> ParameterWorkerScope::seen()
{
    std::lock_guard<std::mutex> lock(workerSeenMutex);
    return {workerSeen.begin(), workerSeen.end()};
}

void ParameterWorkerScope::clearSeen()
{
    std::lock_guard<std::mutex> lock(workerSeenMutex);
    workerSeen.clear();
}

void ParameterWorkerScope::check(const ParameterGrp* group, const char* name, bool write)
{
    if (!workerScope || inWorkerCheck) {
        return;
    }
    inWorkerCheck = true;
    // The group's path walks parents only, never the DOM
    std::string key = group->GetPath() + "/" + (name ? name : "") + " (" + workerScope + ")";
    bool first = false;
    {
        std::lock_guard<std::mutex> lock(workerSeenMutex);
        first = workerSeen.insert(key).second;
    }
    if (first) {
        Base::Console().Log("Parameter %s on a worker thread: %s\n",
                            write ? "written" : "read",
                            key.c_str());
        // FC_PARAM_WORKER_REPORT=<file>: each one appended there too, for an
        // audit over a whole test run
        if (const char* report = std::getenv("FC_PARAM_WORKER_REPORT")) {
            std::lock_guard<std::mutex> lock(workerSeenMutex);
            std::ofstream out(report, std::ios::app);
            out << (write ? "written " : "read ") << key << "\n";
        }
    }
    inWorkerCheck = false;
    // "1": every launcher's scope; else a comma-separated list of the
    // launchers whose scopes are strict ("TechDraw,ThreadPool"), so a rig
    // makes one strict once its audit is empty and the others stay logged
    const char* strict = std::getenv("FC_PARAM_WORKER_STRICT");
    bool refuse = false;
    if (strict) {
        if (std::strcmp(strict, "1") == 0) {
            refuse = true;
        }
        else {
            std::string list = std::string(",") + strict + ",";
            refuse = list.find(std::string(",") + workerScope + ",") != std::string::npos;
        }
    }
    if (refuse) {
        FC_THROWM(Base::RuntimeError,
                  "parameter " << (write ? "written" : "read") << " on a worker thread: "
                               << key);
    }
}

// ParameterSerializer
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
ParameterSerializer::ParameterSerializer(const std::string& fn)
    : filename(fn)
{}

ParameterSerializer::~ParameterSerializer() = default;

void ParameterSerializer::SaveDocument(const ParameterManager& mgr)
{
    mgr.SaveDocument(filename.c_str());
}

int ParameterSerializer::LoadDocument(ParameterManager& mgr)
{
    return mgr.LoadDocument(filename.c_str());
}

bool ParameterSerializer::LoadOrCreateDocument(ParameterManager& mgr)
{
    return mgr.LoadOrCreateDocument(filename.c_str());
}

//**************************************************************************
//**************************************************************************
// ParameterManager
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

static XercesDOMParser::ValSchemes gValScheme = XercesDOMParser::Val_Auto;

//**************************************************************************
// Construction/Destruction

/** Default construction
 */
ParameterManager::ParameterManager()
{
    _Manager = this;
    {
        std::lock_guard<std::mutex> guard(sessionOnlyLock());
        liveManagers().insert(this);
    }

    // initialize the XML system
    Init();

    // ---------------------------------------------------------------------------
    //  Local data
    //
    //  gXmlFile
    //      The path to the file to parser. Set via command line.
    //
    //  gDoNamespaces
    //      Indicates whether namespace processing should be done.
    //
    //  gDoSchema
    //      Indicates whether schema processing should be done.
    //
    //  gSchemaFullChecking
    //      Indicates whether full schema constraint checking should be done.
    //
    //  gDoCreate
    //      Indicates whether entity reference nodes needs to be created or not.
    //      Defaults to false.
    //
    //  gOutputEncoding
    //      The encoding we are to output in. If not set on the command line,
    //      then it is defaults to the encoding of the input XML file.
    //
    //  gMyEOLSequence
    //      The end of line sequence we are to output.
    //
    //  gSplitCdataSections
    //      Indicates whether split-cdata-sections is to be enabled or not.
    //
    //  gDiscardDefaultContent
    //      Indicates whether default content is discarded or not.
    //
    //  gUseFilter
    //      Indicates if user wants to plug in the DOMPrintFilter.
    //
    //  gValScheme
    //      Indicates what validation scheme to use. It defaults to 'auto', but
    //      can be set via the -v= command.
    //
    // ---------------------------------------------------------------------------

    gDoNamespaces = false;
    gDoSchema = false;
    gSchemaFullChecking = false;
    gDoCreate = true;

    gOutputEncoding = nullptr;
    gMyEOLSequence = nullptr;

    gSplitCdataSections = true;
    gDiscardDefaultContent = true;
    gUseFilter = true;
    gFormatPrettyPrint = true;
}

/** Destruction
 * complete destruction of the object
 */
ParameterManager::~ParameterManager()
{
    {
        std::lock_guard<std::mutex> guard(sessionOnlyLock());
        liveManagers().erase(this);
    }
    _Reset();
    delete _pDocument;
    delete paramSerializer;
}

Base::Reference<ParameterManager> ParameterManager::Create()
{
    return {new ParameterManager()};
}

void ParameterManager::Init()
{
    static bool Init = false;
    if (!Init) {
        try {
            XMLPlatformUtils::Initialize();
        }
        catch (const XMLException& toCatch) {
#if defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN)
            std::ostringstream err;
#else
            std::stringstream err;
#endif
            char* pMsg = XMLString::transcode(toCatch.getMessage());
            err << "Error during Xerces-c Initialization.\n"
                << "  Exception message:" << pMsg;
            XMLString::release(&pMsg);
            THROWM(XMLBaseException, err.str().c_str());
        }
        Init = true;
    }
}

void ParameterManager::Terminate()
{
    XMLTools::terminate();
    XMLPlatformUtils::Terminate();
}

//**************************************************************************
// Serializer handling

void ParameterManager::SetSerializer(ParameterSerializer* ps)
{
    if (paramSerializer != ps) {
        delete paramSerializer;
    }
    paramSerializer = ps;
}

bool ParameterManager::HasSerializer() const
{
    return (paramSerializer != nullptr);
}

const std::string& ParameterManager::GetSerializeFileName() const
{
    static const std::string _dummy;
    return paramSerializer ? paramSerializer->GetFileName() : _dummy;
}

int ParameterManager::LoadDocument()
{
    if (paramSerializer) {
        return paramSerializer->LoadDocument(*this);
    }

    return -1;
}

bool ParameterManager::LoadOrCreateDocument()
{
    if (paramSerializer) {
        return paramSerializer->LoadOrCreateDocument(*this);
    }

    return false;
}

void ParameterManager::SaveDocument() const
{
    if (paramSerializer) {
        paramSerializer->SaveDocument(*this);
    }
}

//**************************************************************************
// Document handling

bool ParameterManager::LoadOrCreateDocument(const char* sFileName)
{
    Base::FileInfo file(sFileName);
    if (file.exists()) {
        LoadDocument(sFileName);
        return false;
    }

    CreateDocument();
    return true;
}

namespace
{

/// Why the last LoadDocument() of this thread did not read its input whole;
/// empty when it did
thread_local std::string lastLoadError;

std::filesystem::path toPath(const Base::FileInfo& file)
{
#if defined(FC_OS_WIN32)
    return {file.toStdWString()};
#else
    return {file.filePath()};
#endif
}

long processId()
{
#if defined(FC_OS_WIN32)
    return _getpid();
#else
    return static_cast<long>(getpid());
#endif
}

/// A parameter file that could not be read whole is copied aside before
/// anything saves over it -- "<file>.unreadable-<yyyymmdd-hhmmss>" beside it
/// -- and said in the Report view. The session goes on with what could be
/// read (an empty configuration, or the part before the damage), as it did;
/// but the user's bytes stay on disk, where before the next save destroyed
/// them (2026-11-30).
std::string stampNow();

void keepUnreadable(const Base::FileInfo& file, const std::string& why)
{
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path path = toPath(file);
    const auto size = fs::file_size(path, ec);
    if (ec || size == 0) {
        Base::Console().Error("The parameter file %s could not be read (%s)\n",
                              file.filePath().c_str(),
                              why.c_str());
        return;
    }
    std::string suffix = std::string(".unreadable-") + stampNow();
    fs::path copy = path;
    copy += suffix;
    for (int n = 1; fs::exists(copy, ec) && n < 100; ++n) {
        copy = path;
        copy += suffix + "-" + std::to_string(n);
    }
    ec.clear();
    fs::copy_file(path, copy, ec);
    const std::string kept =
        file.filePath() + copy.filename().string().substr(path.filename().string().size());
    if (ec) {
        Base::Console().Error("The parameter file %s could not be read whole (%s), and could "
                              "not be kept aside as %s: %s\n",
                              file.filePath().c_str(),
                              why.c_str(),
                              kept.c_str(),
                              ec.message().c_str());
        return;
    }
    Base::Console().Error("The parameter file %s could not be read whole (%s). It is kept as %s; "
                          "this session goes on with what could be read\n",
                          file.filePath().c_str(),
                          why.c_str(),
                          kept.c_str());
}

/// "yyyymmdd-hhmmss", local time: the stamp of the copies kept beside a file
std::string stampNow()
{
    char stamp[32] {};
    const std::time_t now = std::time(nullptr);
    std::tm local {};
#if defined(FC_OS_WIN32)
    localtime_s(&local, &now);
#else
    localtime_r(&now, &local);
#endif
    std::strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", &local);
    return stamp;
}

#if defined(FC_OS_WIN32)
std::string windowsError(DWORD err)
{
    return std::system_category().message(static_cast<int>(err)) + " (" + std::to_string(err)
        + ")";
}
#endif

/// One read of \a file whole into \a out. On Windows through a handle that
/// shares reading, writing AND deleting: Xerces' own file input shared no
/// delete, so a program reading its parameter file kept another from
/// replacing it -- 8 tries a save under a reader, and 2 saves in 3 given up
/// (measured 2026-11-30) -- and was itself refused the file while it was
/// being replaced. Shared so, a reader holds the file it opened while a save
/// puts the new one in its place.
bool readShared(const Base::FileInfo& file, std::string& out, std::string& why)
{
    out.clear();
#if defined(FC_OS_WIN32)
    HANDLE h = CreateFileW(file.toStdWString().c_str(),
                           GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr,
                           OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL,
                           nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        why = windowsError(GetLastError());
        return false;
    }
    char buf[65536];
    DWORD got = 0;
    bool ok = true;
    for (;;) {
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            why = windowsError(GetLastError());
            ok = false;
            break;
        }
        if (got == 0) {
            break;
        }
        out.append(buf, got);
    }
    CloseHandle(h);
    return ok;
#else
    errno = 0;
    std::ifstream in(file.filePath(), std::ios::binary);
    if (!in) {
        why = std::strerror(errno ? errno : EIO);
        return false;
    }
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    if (in.bad()) {
        why = "a read error";
        return false;
    }
    return true;
#endif
}

/// How long, and how many times, an existing parameter file that cannot be
/// opened is tried, and a save's rename: about a second, as the save always
/// tried
constexpr int fileTries = 10;
constexpr int fileTryMs = 100;

/// Whether this process may write \a target in place -- what a save in place
/// would have met, not the owner's mode bit: a file owned by another account
/// (root's, after one start under sudo) has the bit and is not this
/// process's to write, yet a rename in the user's own folder would have
/// replaced it (mini, 2026-11-30).
bool mayWrite(const std::filesystem::path& target, std::string& why)
{
#if defined(FC_OS_WIN32)
    const DWORD attrs = GetFileAttributesW(target.c_str());
    if (attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_READONLY)) {
        why = "it is read-only";
        return false;
    }
    // The ACL decides: an open for writing, closed at once, shared every way
    // so a reader neither stops it nor is stopped
    HANDLE h = CreateFileW(target.c_str(),
                           GENERIC_WRITE,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr,
                           OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL,
                           nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        const DWORD err = GetLastError();
        // Held by another program without write sharing is not a denial: the
        // rename is what has to get past it
        if (err == ERROR_SHARING_VIOLATION || err == ERROR_LOCK_VIOLATION) {
            return true;
        }
        why = windowsError(err);
        return false;
    }
    CloseHandle(h);
    return true;
#else
    if (access(target.c_str(), W_OK) != 0) {
        why = std::strerror(errno);
        return false;
    }
    return true;
#endif
}

/// One rename of \a temp over \a target. On Windows the POSIX-semantics
/// rename (Windows 10 1607 and later, NTFS): it replaces a target others
/// hold open with delete sharing, as a reader of ours does, where
/// MoveFileEx still failed one try in three. Where it is not supported (an
/// older Windows, FAT, some network volumes) \a posix is cleared and
/// MoveFileEx is used from then on.
bool renameOver(const std::filesystem::path& temp,
                const std::filesystem::path& target,
                bool& posix,
                std::string& why)
{
#if defined(FC_OS_WIN32)
    if (posix) {
        HANDLE h = CreateFileW(temp.c_str(),
                               DELETE | SYNCHRONIZE,
                               FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                               nullptr,
                               OPEN_EXISTING,
                               FILE_ATTRIBUTE_NORMAL,
                               nullptr);
        if (h == INVALID_HANDLE_VALUE) {
            why = windowsError(GetLastError());
            return false;
        }
        const std::wstring to = target.wstring();
        const size_t bytes = sizeof(FILE_RENAME_INFO) + to.size() * sizeof(wchar_t);
        std::vector<char> buf(bytes, 0);
        auto* info = reinterpret_cast<FILE_RENAME_INFO*>(buf.data());
        // FILE_RENAME_FLAG_REPLACE_IF_EXISTS | FILE_RENAME_FLAG_POSIX_SEMANTICS,
        // spelled out: older SDKs name neither
        info->Flags = 0x1 | 0x2;
        info->RootDirectory = nullptr;
        info->FileNameLength = static_cast<DWORD>(to.size() * sizeof(wchar_t));
        memcpy(info->FileName, to.c_str(), info->FileNameLength);
        // FileRenameInfoEx, 22
        const BOOL ok = SetFileInformationByHandle(h,
                                                   static_cast<FILE_INFO_BY_HANDLE_CLASS>(22),
                                                   info,
                                                   static_cast<DWORD>(bytes));
        const DWORD err = ok ? 0 : GetLastError();
        CloseHandle(h);
        if (ok) {
            return true;
        }
        if (err != ERROR_INVALID_PARAMETER && err != ERROR_NOT_SUPPORTED
            && err != ERROR_INVALID_FUNCTION) {
            why = windowsError(err);
            return false;
        }
        posix = false;
    }
    if (MoveFileExW(temp.c_str(), target.c_str(), MOVEFILE_REPLACE_EXISTING)) {
        return true;
    }
    why = windowsError(GetLastError());
    return false;
#else
    (void)posix;
    std::error_code ec;
    std::filesystem::rename(temp, target, ec);
    if (ec) {
        why = ec.message();
        return false;
    }
    return true;
#endif
}

/// The copies "<file>.notsaved-<stamp>" beside \a target, newest first
std::vector<std::filesystem::path> notSavedCopies(const std::filesystem::path& target)
{
    namespace fs = std::filesystem;
    std::vector<fs::path> out;
    std::error_code ec;
    const std::string prefix = target.filename().string() + ".notsaved-";
    for (fs::directory_iterator it(target.parent_path(), ec), end; !ec && it != end;
         it.increment(ec)) {
        const std::string n = it->path().filename().string();
        if (n.size() > prefix.size() && n.compare(0, prefix.size(), prefix) == 0) {
            out.push_back(it->path());
        }
    }
    // The stamp sorts as the time does
    std::sort(out.begin(), out.end(), [](const fs::path& a, const fs::path& b) {
        return a.filename().string() > b.filename().string();
    });
    return out;
}

/// A save that used all its tries keeps what it wrote: \a temp is renamed
/// beside \a target as "<file>.notsaved-<stamp>" -- in the same folder, so
/// this rename cannot meet the lock the other did -- rather than removed.
/// Most saves happen at exit, when no one reads the Report view: without it
/// the session's settings were gone with one unread line. Only the newest
/// three are kept. Returns the copy's path, empty when it could not be kept.
std::filesystem::path keepNotSaved(const std::filesystem::path& temp,
                                   const std::filesystem::path& target)
{
    namespace fs = std::filesystem;
    std::error_code ec;
    fs::path copy = target;
    copy += ".notsaved-" + stampNow();
    const fs::path base = copy;
    for (int n = 1; fs::exists(copy, ec) && n < 100; ++n) {
        copy = base;
        copy += "-" + std::to_string(n);
    }
    ec.clear();
    fs::rename(temp, copy, ec);
    if (ec) {
        fs::remove(temp, ec);
        return {};
    }
    auto copies = notSavedCopies(target);
    for (size_t i = 3; i < copies.size(); ++i) {
        fs::remove(copies[i], ec);
    }
    return copy;
}

}  // namespace

int ParameterManager::LoadDocument(const char* sFileName)
{
    namespace fs = std::filesystem;
    Base::FileInfo file(sFileName);
    lastLoadError.clear();
    // Read whole into memory first, through a handle that keeps no one from
    // replacing the file (readShared), and parsed from there. An existing
    // file that cannot be opened -- held by another program without
    // sharing, denied -- is tried again for about a second; if it still
    // cannot be, it is NOT taken for a missing one: the manager goes on with
    // default settings, marked not loaded, and every save to that file is
    // refused for the session (SaveDocument), which would otherwise replace
    // the user's settings with the defaults (notes, 2026-11-30). A document
    // is always made then: before, a failed open left none, and every group
    // asked for after was invalid.
    std::string bytes;
    std::string why;
    bool read = false;
    int tries = 0;
    for (;;) {
        ++tries;
        read = readShared(file, bytes, why);
        if (read || tries >= fileTries) {
            break;
        }
        std::error_code ec;
        if (!fs::exists(toPath(file), ec)) {
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(fileTryMs));
    }
    if (!read) {
        _notLoadedFile = file.filePath();
        _notLoadedWhy = why;
        lastLoadError = why;
        if (!_pDocument) {
            CreateDocument();
        }
        Base::Console().Error("The parameter file %s could not be opened (%s; %d tries over "
                              "%.1f s). This session goes on with default settings, and "
                              "nothing will be saved to that file\n",
                              file.filePath().c_str(),
                              why.c_str(),
                              tries,
                              (tries - 1) * fileTryMs / 1000.0);
        return 0;
    }
    _notLoadedFile.clear();
    _notLoadedWhy.clear();
    // A save that could not replace this file kept what it wrote beside it
    {
        const auto copies = notSavedCopies(toPath(file));
        if (!copies.empty()) {
            Base::Console().Warning("The parameter file %s has %d copies of settings a save "
                                    "could not put in its place; the newest is %s\n",
                                    file.filePath().c_str(),
                                    static_cast<int>(copies.size()),
                                    copies.front().filename().string().c_str());
        }
    }
    // Written by a program that did not look: it would be read as far as such a character
    // (register 1610)
    if (saysUtf8(bytes.data(), bytes.size())) {
        std::size_t length = bytes.size();
        if (makeReadable(bytes.data(), length, true)) {
            Base::Console().Warning("The parameter file %s has characters that no such file can "
                                    "have; a blank or a mark stands for each\n",
                                    file.filePath().c_str());
        }
    }
    int loaded = 0;
    try {
        static const char bufId[] = "parameter file";
        MemBufInputSource inputSource(reinterpret_cast<const XMLByte*>(bytes.data()),
                                      bytes.size(),
                                      bufId);
        loaded = LoadDocument(inputSource);
    }
    catch (const Base::Exception& e) {
        std::cerr << e.what() << std::endl;
        keepUnreadable(file, lastLoadError.empty() ? std::string(e.what()) : lastLoadError);
        throw;
    }
    catch (...) {
        std::cerr << "An error occurred during parsing\n " << std::endl;
        keepUnreadable(file, lastLoadError.empty() ? std::string("a parse error") : lastLoadError);
        throw;
    }
    if (loaded != 1) {
        keepUnreadable(file, lastLoadError.empty() ? std::string("a parse error") : lastLoadError);
        // The session goes on with what could be read, or an empty
        // configuration: never with no document
        if (!_pDocument) {
            CreateDocument();
        }
    }
    return loaded;
}

int ParameterManager::LoadDocument(const XERCES_CPP_NAMESPACE_QUALIFIER InputSource& inputSource)
{
    // A group someone holds stays on the document it was made on: what is
    // loaded could not be read through it, and what it writes would not be in
    // the document saved next (register 565). Refused, the manager untouched.
    if (_HeldOutside()) {
        THROWM(Base::RuntimeError,
               "ParameterManager::LoadDocument: a group of this manager is in use; "
               "load into a new ParameterManager and copy");
    }
    //
    //  Create our parser, then attach an error handler to the parser.
    //  The parser will call back to methods of the ErrorHandler if it
    //  discovers errors during the course of parsing the XML document.
    //
    XercesDOMParser* parser = new PlainXMLParser;
    parser->setValidationScheme(gValScheme);
    parser->setDoNamespaces(gDoNamespaces);
    parser->setDoSchema(gDoSchema);
    parser->setValidationSchemaFullChecking(gSchemaFullChecking);
    parser->setCreateEntityReferenceNodes(gDoCreate);

    DOMTreeErrorReporter* errReporter = new DOMTreeErrorReporter();
    parser->setErrorHandler(errReporter);

    //
    //  Parse the XML file, catching any XML exceptions that might propagate
    //  out of it.
    //
    bool errorsOccured = false;
    std::string refused;
    try {
        parser->parse(inputSource);
    }

    catch (const Base::Exception& e) {
        refused = e.what();
        errorsOccured = true;
    }

    catch (const XMLException& e) {
        std::cerr << "An error occurred during parsing\n   Message: " << StrX(e.getMessage())
                  << std::endl;
        errorsOccured = true;
    }

    catch (const DOMException& e) {
        std::cerr << "A DOM error occurred during parsing\n   DOMException code: " << e.code
                  << std::endl;
        errorsOccured = true;
    }

    catch (...) {
        std::cerr << "An error occurred during parsing\n " << std::endl;
        errorsOccured = true;
    }

    // A fatal error in the parse is a failed load even when a root was
    // found: what was built is the part before the damage. It is adopted
    // (the session goes on with it, as it did), but said: 0, and the reason,
    // where until 2026-11-30 the error reporter's flag was read by nobody and
    // a file cut short loaded as the whole of the settings.
    lastLoadError = errReporter->firstMessage;
    const bool sawErrors = errReporter->getSawErrors();
    if (errorsOccured) {
        if (lastLoadError.empty()) {
            lastLoadError = refused.empty() ? std::string("a parse error") : refused;
        }
        delete parser;
        delete errReporter;
        return 0;
    }

    XERCES_CPP_NAMESPACE_QUALIFIER DOMDocument* before = _pDocument;
    _pDocument = parser->adoptDocument();
    delete parser;
    delete errReporter;

    if (!_pDocument) {
        THROWM(XMLBaseException, "Malformed Parameter document: Invalid document");
    }

    DOMElement* rootElem = _pDocument->getDocumentElement();
    if (!rootElem) {
        THROWM(XMLBaseException, "Malformed Parameter document: Root group not found");
    }

    _pGroupNode = FindElement(rootElem, "FCParamGroup", "Root");

    if (!_pGroupNode) {
        THROWM(XMLBaseException, "Malformed Parameter document: Root group not found");
    }

    // A session-only parameter a file still holds (written before it was
    // made one) does not come back with it (ParameterSessionOnly.h): taken
    // off the document loaded, the one that is live from here
    removeSessionOnlyElements(_pGroupNode);

    // The groups made on the document before, which no one holds (checked
    // above), and the index of its root's children go with it: the next
    // GetGroup() reads the document loaded (register 565).
    _GroupMap.clear();
    _IndexInvalidate();
    if (before != _pDocument) {
        delete before;
    }

    if (sawErrors) {
        if (lastLoadError.empty()) {
            lastLoadError = "a parse error";
        }
        return 0;
    }
    return 1;
}

void ParameterManager::SaveDocument(const char* sFileName) const
{
    // Written beside the file and renamed over it, never in place
    // (2026-11-30). A save in place truncated the file and wrote it in
    // chunks, and a program starting meanwhile read it empty or cut short:
    // an empty file loads as an empty configuration, a cut one as the part
    // before the cut -- and, until then, the start saved that over the file
    // at once. Serialized to memory first, so a failed write is seen (the
    // serializer into a file reported none); then the bytes go to
    // "<file>.<pid>.tmp", which replaces the file by rename.
    //   - A link stays a link: its target is what is written.
    //   - A file this process may not write is not replaced; a save in place
    //     would have failed there. Decided by access (mayWrite), not the
    //     owner's mode bit. On POSIX no test tells the two apart -- a file of
    //     another owner needs root to make -- so the code is what holds it
    //     there; on Windows aFileThisProcessMayNotWriteIsNotReplaced does.
    //   - A failed write fails aloud with the path, removes the temporary and
    //     leaves the old file as it was.
    //   - A rename that still fails after its tries over about a second (on
    //     Windows another process holding the file open without delete
    //     sharing) leaves the old file as it was too, and keeps what it wrote
    //     beside it as "<file>.notsaved-<stamp>" (keepNotSaved), said aloud
    //     and named at the next load. Neither ever falls back to writing in
    //     place, which would bring the race back exactly when two programs
    //     are at the file.
    //   - A "<file>.<pid>.tmp" left by a process killed mid-save is read by
    //     nothing, and a later save by a process of the same pid replaces it.
    namespace fs = std::filesystem;
    Base::FileInfo file(sFileName);
    const std::string path = file.filePath();
    const char* name = path.c_str();
    std::error_code ec;
    fs::path target = toPath(file);
    if (fs::is_symlink(target, ec)) {
        fs::path real = fs::canonical(target, ec);
        if (!ec) {
            target = std::move(real);
        }
    }
    ec.clear();
    // A file this manager could not read is not saved over: what it holds
    // now is the defaults, and the user's settings are still in the file
    if (!_notLoadedFile.empty()) {
        std::error_code same;
        if (_notLoadedFile == path
            || fs::equivalent(toPath(Base::FileInfo(_notLoadedFile)), target, same)) {
            Base::Console().Error("The parameter file %s is not saved: it could not be read "
                                  "when this session started (%s), and saving would replace "
                                  "the settings in it with the defaults\n",
                                  name,
                                  _notLoadedWhy.c_str());
            return;
        }
    }
    const bool existed = fs::exists(target, ec);
    fs::perms perms = fs::perms::unknown;
    if (existed) {
        perms = fs::status(target, ec).permissions();
        std::string denied;
        if (!mayWrite(target, denied)) {
            Base::Console().Error("The parameter file %s is not saved: it may not be written "
                                  "(%s)\n",
                                  name,
                                  denied.c_str());
            return;
        }
    }

    MemBufFormatTarget buffer;
    SaveDocument(&buffer);
    if (!_pDocument || buffer.getLen() == 0) {
        Base::Console().Error("The parameter file %s is not saved: nothing to write\n", name);
        return;
    }
    std::string bytes(reinterpret_cast<const char*>(buffer.getRawBuffer()), buffer.getLen());
    // Nor is a part of them put in the place of all: what broke the writing off is said
    if (bytes.find("</FCParameters>", bytes.size() - std::min<std::size_t>(bytes.size(), 64))
        == std::string::npos) {
        Base::Console().Error("The parameter file %s is not saved: its new content is not "
                              "whole\n", name);
        return;
    }

    fs::path temp = target;
    temp += "." + std::to_string(processId()) + ".tmp";
    {
        std::ofstream out(temp, std::ios::out | std::ios::binary | std::ios::trunc);
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        out.close();
        if (!out) {
            std::error_code ignored;
            if (fs::is_regular_file(temp, ignored)) {
                fs::remove(temp, ignored);
            }
            Base::Console().Error("The parameter file %s is not saved: its new content could "
                                  "not be written\n",
                                  name);
            return;
        }
    }
    if (existed && perms != fs::perms::unknown) {
        fs::permissions(temp, perms, ec);
        ec.clear();
    }
    bool posix = true;
    std::string why;
    int tries = 0;
    const auto start = std::chrono::steady_clock::now();
    for (;;) {
        ++tries;
        if (renameOver(temp, target, posix, why)) {
            return;
        }
        // Each try said at log level: how long saves wait is measured, not
        // guessed from the wall clock
        Base::Console().Log("ParameterSave: %s: try %d failed: %s\n", name, tries, why.c_str());
        if (tries >= fileTries) {
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(fileTryMs));
    }
    const double waited =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    const fs::path kept = keepNotSaved(temp, target);
    if (kept.empty()) {
        Base::Console().Error("The parameter file %s is not saved: it could not be replaced in "
                              "%d tries over %.1f s (%s). The settings of this session are NOT "
                              "saved\n",
                              name,
                              tries,
                              waited,
                              why.c_str());
        return;
    }
    Base::Console().Error("The parameter file %s is not saved: it could not be replaced in %d "
                          "tries over %.1f s (%s). The settings of this session are NOT saved "
                          "in it; they are kept beside it as %s\n",
                          name,
                          tries,
                          waited,
                          why.c_str(),
                          kept.filename().string().c_str());
}

namespace
{

/// Whether an XML has room for all of a text; else `fitting` is what goes in its place:
/// a blank for a control character, U+FFFD for the others and for half a pair
bool fitsXml(const XMLCh* text, std::basic_string<XMLCh>& fitting)
{
    constexpr XMLCh mark = 0xFFFD;
    const auto isHigh = [](XMLCh c) { return c >= 0xD800 && c <= 0xDBFF; };
    const auto isLow = [](XMLCh c) { return c >= 0xDC00 && c <= 0xDFFF; };
    bool fits = true;
    fitting.clear();
    for (; text && *text; ++text) {
        const XMLCh c = *text;
        if (isHigh(c) && isLow(text[1])) {
            fitting += c;
            fitting += *++text;
        }
        else if (c < 0x20 && c != 0x9 && c != 0xA && c != 0xD) {
            fitting += XMLCh(0x20);
            fits = false;
        }
        else if (isHigh(c) || isLow(c) || c >= 0xFFFE) {
            fitting += mark;
            fits = false;
        }
        else {
            fitting += c;
        }
    }
    return fits;
}

/// Makes every name and text below a node one that is written: the serializer throws at
/// a character that an XML has no room for, whoever has set it (register 1610)
void makeFitting(DOMNode* node)
{
    std::basic_string<XMLCh> fitting;
    if (DOMNamedNodeMap* attributes = node->getAttributes()) {
        for (XMLSize_t i = 0; i < attributes->getLength(); ++i) {
            DOMNode* attribute = attributes->item(i);
            if (!fitsXml(attribute->getNodeValue(), fitting)) {
                attribute->setNodeValue(fitting.c_str());
            }
        }
    }
    else if (node->getNodeType() == DOMNode::TEXT_NODE
             && !fitsXml(node->getNodeValue(), fitting)) {
        node->setNodeValue(fitting.c_str());
    }
    for (DOMNode* child = node->getFirstChild(); child; child = child->getNextSibling()) {
        makeFitting(child);
    }
}

}  // namespace

void ParameterManager::SaveDocument(XMLFormatTarget* pFormatTarget) const
{
    try {
        if (_pDocument) {
            makeFitting(_pDocument);
        }
        std::unique_ptr<DOMPrintFilter> myFilter;
        std::unique_ptr<DOMErrorHandler> myErrorHandler;

        // get a serializer, an instance of DOMWriter
        XMLCh tempStr[100];
        XMLString::transcode("LS", tempStr, 99);
        DOMImplementation* impl = DOMImplementationRegistry::getDOMImplementation(tempStr);
        DOMLSSerializer* theSerializer =
            static_cast<DOMImplementationLS*>(impl)->createLSSerializer();

        // set user specified end of line sequence and output encoding
        theSerializer->setNewLine(gMyEOLSequence);


        //
        // do the serialization through DOMWriter::writeNode();
        //
        if (_pDocument) {
            DOMLSOutput* theOutput = static_cast<DOMImplementationLS*>(impl)->createLSOutput();
            theOutput->setEncoding(gOutputEncoding);

            if (gUseFilter) {
                myFilter = std::make_unique<DOMPrintFilter>(
                    DOMNodeFilter::SHOW_ELEMENT | DOMNodeFilter::SHOW_ATTRIBUTE
                    | DOMNodeFilter::SHOW_DOCUMENT_TYPE | DOMNodeFilter::SHOW_TEXT);
                theSerializer->setFilter(myFilter.get());
            }

            // plug in user's own error handler
            myErrorHandler = std::make_unique<DOMPrintErrorHandler>();
            DOMConfiguration* config = theSerializer->getDomConfig();
            config->setParameter(XMLUni::fgDOMErrorHandler, myErrorHandler.get());

            // set feature if the serializer supports the feature/mode
            if (config->canSetParameter(XMLUni::fgDOMWRTSplitCdataSections, gSplitCdataSections)) {
                config->setParameter(XMLUni::fgDOMWRTSplitCdataSections, gSplitCdataSections);
            }

            if (config->canSetParameter(XMLUni::fgDOMWRTDiscardDefaultContent,
                                        gDiscardDefaultContent)) {
                config->setParameter(XMLUni::fgDOMWRTDiscardDefaultContent, gDiscardDefaultContent);
            }

            if (config->canSetParameter(XMLUni::fgDOMWRTFormatPrettyPrint, gFormatPrettyPrint)) {
                config->setParameter(XMLUni::fgDOMWRTFormatPrettyPrint, gFormatPrettyPrint);
            }

            theOutput->setByteStream(pFormatTarget);
            theSerializer->write(_pDocument, theOutput);

            theOutput->release();
        }

        theSerializer->release();
    }
    catch (XMLException& e) {
        std::cerr << "An error occurred during creation of output transcoder. Msg is:" << std::endl
                  << StrX(e.getMessage()) << std::endl;
    }
    // The settings are saved as the program ends, where nobody else catches it: what has
    // been written so far is not whole, which who asked for it sees
    catch (const DOMException& e) {
        Base::Console().Error("The settings cannot be written: %s\n",
                              StrX(e.getMessage()).c_str());
    }
    catch (const std::bad_alloc&) {
        throw;
    }
    catch (...) {
        Base::Console().Error("The settings cannot be written\n");
    }
}

void ParameterManager::CreateDocument()
{
    // creating a document from screatch
    DOMImplementation* impl =
        DOMImplementationRegistry::getDOMImplementation(XStr("Core").unicodeForm());
    delete _pDocument;
    _pDocument = impl->createDocument(nullptr,  // root element namespace URI.
                                      XStr("FCParameters").unicodeForm(),  // root element name
                                      nullptr);  // document type object (DTD).

    // creating the node for the root group
    DOMElement* rootElem = _pDocument->getDocumentElement();
    _pGroupNode = _pDocument->createElement(XStr("FCParamGroup").unicodeForm());
    _pGroupNode->setAttribute(XStr("Name").unicodeForm(), XStr("Root").unicodeForm());
    rootElem->appendChild(_pGroupNode);
}

void ParameterManager::CheckDocument() const
{
    if (!_pDocument) {
        return;
    }

    try {
        //
        // Plug in a format target to receive the resultant
        // XML stream from the serializer.
        //
        // LocalFileFormatTarget prints the resultant XML stream
        // to a file once it receives any thing from the serializer.
        //
        MemBufFormatTarget myFormTarget;
        SaveDocument(&myFormTarget);

        // Either use the file saved on disk or write the current XML into a buffer in memory
        // const char* xmlFile = "...";
        MemBufInputSource xmlFile(myFormTarget.getRawBuffer(), myFormTarget.getLen(), "(memory)");

        // Either load the XSD file from disk or use the built-in string
        // const char* xsdFile = "...";
        std::string xsdStr(xmlSchemeString);
        MemBufInputSource xsdFile(reinterpret_cast<const XMLByte*>(xsdStr.c_str()),
                                  xsdStr.size(),
                                  "Parameter.xsd");

        // See
        // http://apache-xml-project.6118.n7.nabble.com/validating-xml-with-xsd-schema-td17515.html
        //
        XercesDOMParser parser;
        Grammar* grammar = parser.loadGrammar(xsdFile, Grammar::SchemaGrammarType, true);
        if (!grammar) {
            Base::Console().Error("Grammar file cannot be loaded.\n");
            return;
        }

        parser.setExternalNoNamespaceSchemaLocation("Parameter.xsd");
        // parser.setExitOnFirstFatalError(true);
        // parser.setValidationConstraintFatal(true);
        parser.cacheGrammarFromParse(true);
        parser.setValidationScheme(XercesDOMParser::Val_Auto);
        parser.setDoNamespaces(true);
        parser.setDoSchema(true);
        XMLTools::onlyTheText(parser);

        DOMTreeErrorReporter errHandler;
        parser.setErrorHandler(&errHandler);
        parser.parse(xmlFile);

        if (parser.getErrorCount() > 0) {
            Base::Console().Error("Unexpected XML structure detected: %zu errors\n",
                                  parser.getErrorCount());
        }
    }
    catch (XMLException& e) {
        std::cerr << "An error occurred while checking document. Msg is:" << std::endl
                  << StrX(e.getMessage()) << std::endl;
    }
}

//**************************************************************************
//**************************************************************************
// DOMTreeErrorReporter
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

void DOMTreeErrorReporter::warning(const SAXParseException& /*exc*/)
{
    //
    // Ignore all warnings.
    //
}

void DOMTreeErrorReporter::error(const SAXParseException& toCatch)
{
    fSawErrors = true;
    if (firstMessage.empty()) {
        std::ostringstream said;
        said << "line " << toCatch.getLineNumber() << ", column " << toCatch.getColumnNumber()
             << ": " << StrX(toCatch.getMessage());
        firstMessage = said.str();
    }
    std::cerr << "Error at file \"" << StrX(toCatch.getSystemId()) << "\", line "
              << toCatch.getLineNumber() << ", column " << toCatch.getColumnNumber()
              << "\n   Message: " << StrX(toCatch.getMessage()) << std::endl;
}

void DOMTreeErrorReporter::fatalError(const SAXParseException& toCatch)
{
    fSawErrors = true;
    if (firstMessage.empty()) {
        std::ostringstream said;
        said << "line " << toCatch.getLineNumber() << ", column " << toCatch.getColumnNumber()
             << ": " << StrX(toCatch.getMessage());
        firstMessage = said.str();
    }
    std::cerr << "Fatal Error at file \"" << StrX(toCatch.getSystemId()) << "\", line "
              << toCatch.getLineNumber() << ", column " << toCatch.getColumnNumber()
              << "\n   Message: " << StrX(toCatch.getMessage()) << std::endl;
}

void DOMTreeErrorReporter::resetErrors()
{
    // No-op in this case
}


//**************************************************************************
//**************************************************************************
// DOMPrintFilter
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
DOMPrintFilter::DOMPrintFilter(ShowType whatToShow)
    : fWhatToShow(whatToShow)
{}

DOMPrintFilter::FilterAction DOMPrintFilter::acceptNode(const DOMNode* node) const
{
    if (XMLString::compareString(node->getNodeName(), XStr("FCParameters").unicodeForm()) == 0) {
        // This node is supposed to have a single FCParamGroup and two text nodes.
        // Over time it can happen that the text nodes collect extra newlines.
        const DOMNodeList* children = node->getChildNodes();
        for (XMLSize_t i = 0; i < children->getLength(); i++) {
            DOMNode* child = children->item(i);
            if (child->getNodeType() == DOMNode::TEXT_NODE) {
                child->setNodeValue(XStr("\n").unicodeForm());
            }
        }
    }

    // Kept in the session, never written (ParameterSessionOnly.h)
    if (isSessionOnlyElement(node)) {
        return DOMNodeFilter::FILTER_REJECT;
    }

    switch (node->getNodeType()) {
        case DOMNode::TEXT_NODE: {
            // Filter out text element if it is under a group node. Note text xml
            // element is plain text in between tags, and we do not store any text
            // there.
            auto parent = node->getParentNode();
            if (parent
                && XMLString::compareString(parent->getNodeName(),
                                            XStr("FCParamGroup").unicodeForm())
                    == 0) {
                return DOMNodeFilter::FILTER_REJECT;
            }
            return DOMNodeFilter::FILTER_ACCEPT;
        }
        case DOMNode::DOCUMENT_TYPE_NODE:
        case DOMNode::DOCUMENT_NODE: {
            return DOMNodeFilter::FILTER_REJECT;  // no effect
        }
        default: {
            return DOMNodeFilter::FILTER_ACCEPT;
        }
    }
}

//**************************************************************************
//**************************************************************************
// DOMPrintErrorHandler
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++


bool DOMPrintErrorHandler::handleError(const DOMError& domError)
{
    // Display whatever error message passed from the serializer
    char* msg = XMLString::transcode(domError.getMessage());
    std::cout << msg << std::endl;
    XMLString::release(&msg);

    // Instructs the serializer to continue serialization if possible.
    return true;
}
