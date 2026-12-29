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

// A recompute made by worker processes (docs/WorkerProcess.md sec 19): the
// kind "recompute" of the document's WorkerPool, and the client that hands
// it out and puts its result in. Both sides go through RecomputeHook, the
// worker to note what each execute() wrote, this process to put that in
// instead of executing.

#include "PreCompiled.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <stdexcept>
#include <deque>
#include <fstream>
#include <functional>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <tuple>
#include <unordered_map>
#include <unordered_set>

#include <QTimer>

#include <nlohmann/json.hpp>

#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/Tools.h>

#include "Animation.h"
#include "Application.h"
#include "Document.h"
#include "DocumentObject.h"
#include "LogMoveKeep.h"
#include "Property.h"
#include "PropertyPythonObject.h"
#include "PropertyRestoreMark.h"
#include "RecomputeHook.h"
#include "TransactionLog.h"
#include "TransactionStore.h"
#include "StringHasher.h"
#include "TransactionValue.h"
#include "WorkerPool.h"
#include "WorkerRecompute.h"
#include "WriteScope.h"
#include <App/WorkerParams.h>

FC_LOG_LEVEL_INIT("Workers", true, true)

using namespace App;
using json = nlohmann::json;

// --------------------------------------------------------------------------
// RecomputeHook

namespace
{
thread_local RecomputeHook* innermost = nullptr;
thread_local unsigned long mintedCount = 0;
thread_local RecomputeHook::Minting* minting = nullptr;
RecomputeHook::Handover handover = nullptr;
thread_local int puttingInDepth = 0;
thread_local LogMoveKeep* innermostKeep = nullptr;

/// Whether a recompute would run `obj` rather than skip it: the test the
/// document's recompute makes (DocumentParams OptimizeRecompute) -- in
/// error, an enforced recompute, or a property that reads touched, a link
/// whose target changed since it was purged included; outputs and
/// no-recompute properties left out (register 437)
bool wouldRun(const DocumentObject& obj)
{
    static const unsigned long long mask = (1ULL << Property::Output)
        | (1ULL << Property::PropOutput) | (1ULL << Property::NoRecompute)
        | (1ULL << Property::PropNoRecompute);
    return obj.isError() || (obj.getLogTouchedBits() & DocumentObject::LogRequested) != 0
        || obj.testPropertyStatus(Property::Touched, mask) != nullptr;
}

/// What this process's last recompute job sent, by object and property
/// name (WorkerRecompute::sent)
std::set<std::pair<std::string, std::string>>& sentWrites()
{
    static std::set<std::pair<std::string, std::string>> set;
    return set;
}
}  // namespace

LogMoveKeep::LogMoveKeep(const Document& doc, Keep keep)
    : doc(doc)
    , keep(std::move(keep))
    , outer(innermostKeep)
{
    innermostKeep = this;
}

LogMoveKeep::~LogMoveKeep()
{
    if (innermostKeep == this) {
        innermostKeep = outer;
        return;
    }
    for (auto k = innermostKeep; k; k = k->outer) {
        if (k->outer == this) {
            k->outer = outer;
            return;
        }
    }
}

LogMoveKeep* LogMoveKeep::of(const Document& doc)
{
    for (auto k = innermostKeep; k; k = k->outer) {
        if (&k->doc == &doc) {
            return k;
        }
    }
    return nullptr;
}

RecomputeHook::RecomputeHook(const Document& doc)
    : _doc(&doc)
    , _outer(innermost)
{
    innermost = this;
}

RecomputeHook::~RecomputeHook()
{
    if (innermost == this) {
        innermost = _outer;
        return;
    }
    for (auto hook = innermost; hook; hook = hook->_outer) {
        if (hook->_outer == this) {
            hook->_outer = _outer;
            return;
        }
    }
}

bool RecomputeHook::make(DocumentObject&, Made&)
{
    return false;
}

void RecomputeHook::executing(DocumentObject&)
{}

void RecomputeHook::executed(DocumentObject&, int, double)
{}

bool RecomputeHook::wasPutIn(const DocumentObject& obj) const
{
    (void)obj;
    return false;
}

bool RecomputeHook::hasResult(const DocumentObject& obj) const
{
    (void)obj;
    return false;
}

bool RecomputeHook::isPutIn(const DocumentObject& obj)
{
    auto doc = obj.getDocument();
    auto hook = doc ? of(*doc) : nullptr;
    return hook && hook->wasPutIn(obj);
}

bool RecomputeHook::linkPutIn(const PropertyLinkBase& prop) const
{
    (void)prop;
    return false;
}

bool RecomputeHook::isLinkPutIn(const PropertyLinkBase& prop)
{
    auto owner = dynamic_cast<const DocumentObject*>(prop.getContainer());
    auto doc = owner ? owner->getDocument() : nullptr;
    auto hook = doc ? of(*doc) : nullptr;
    return hook && hook->linkPutIn(prop);
}

RecomputeHook* RecomputeHook::of(const Document& doc)
{
    for (auto hook = innermost; hook; hook = hook->_outer) {
        if (hook->_doc == &doc) {
            return hook;
        }
    }
    return nullptr;
}

namespace
{
RecomputeHook::Refusal refusal = nullptr;
}

void RecomputeHook::setRefusal(Refusal r)
{
    refusal = r;
}

bool RecomputeHook::refuses(const DocumentObject& obj, std::string& why)
{
    auto doc = obj.getDocument();
    return refusal && doc && !of(*doc) && refusal(obj, why);
}

void RecomputeHook::setHandover(Handover h)
{
    handover = h;
}

bool RecomputeHook::handOver(Document& doc, const std::vector<DocumentObject*>& objs)
{
    return handover && !of(doc) && handover(doc, objs);
}

unsigned long RecomputeHook::minted()
{
    return mintedCount;
}

void RecomputeHook::noteMinted(const DocumentObject& obj, int kind, long before, long after)
{
    ++mintedCount;
    if (minting) {
        auto key = std::make_pair(&obj, kind);
        auto it = minting->counts.find(key);
        if (it == minting->counts.end()) {
            minting->counts[key] = {before, after};
        }
        else {
            it->second.to = std::max(it->second.to, after);
        }
    }
}

RecomputeHook::Minting::Minting()
    : _outer(minting)
{
    minting = this;
}

RecomputeHook::Minting::~Minting()
{
    minting = _outer;
}

RecomputeHook::PuttingIn::PuttingIn()
{
    ++puttingInDepth;
}

RecomputeHook::PuttingIn::~PuttingIn()
{
    --puttingInDepth;
}

bool RecomputeHook::puttingIn()
{
    return puttingInDepth > 0;
}

// --------------------------------------------------------------------------
// The result's file

namespace
{

constexpr const char* RecomputeKind = "recompute";

bool notSaved(const Property& prop)
{
    return WorkerRecompute::notSaved(prop);
}

/** Written by an execute(), whether it is to go back: what a save writes,
 * and what it leaves out though each process does not make it for itself
 * (Prop_Transient, the status or the attribute): an array's shape, the edges
 * a fillet failed at, a boolean's tools. Left out, the one here stayed as
 * the last recompute here had made it (docs/WorkerProcess.md sec 124)
 */
bool goesBack(const Property& prop)
{
    if (!notSaved(prop)) {
        return true;
    }
    if (prop.testStatus(Property::PropNoPersist) || prop.testStatus(Property::Legacy)) {
        return false;
    }
    // No values: touched to tell that a member or a linked object changed,
    // which the put-in of that one tells here
    const char* name = prop.getName();
    return !name || (std::strcmp(name, "_GroupTouched") != 0
                     && std::strcmp(name, "_LinkTouched") != 0);
}

/// The start of a worker's recompute: then its string table's hash, the
/// seconds it took, the strings its values name (a count plus one, then
/// the rows; 0 for none sent, docs/WorkerProcess.md sec 15), the dynamic
/// properties it added (object, name, type, group, doc, attributes, read
/// only, hidden), and each object it executed, in order: its name, whether it came out, its error,
/// its seconds, the one whose execute() ran it (its place plus one, 0 for
/// none; sec 46), what its execute() wrote -- each value's object and
/// property by name, its fragment and its attachments -- and the dynamic
/// properties it removed (object, name); last, those removed once no object
/// was executing (docs/WorkerProcess.md sec 84)
// 05: no notes beside an object's error -- what a TechDraw view said of its
// making is its LateWarnings property, put in with the rest (312)
const char RecomputeMagic[8] = {'F', 'C', 'W', 'R', 'C', 'P', '0', '5'};
/// Workers/PutInFault's value that reads a result as one of the format
/// before, a test's (sec 101)
const char OlderFormatFault[] = "<older format>";

/// The types modules have made here (WorkerRecompute::makeHere)
std::vector<Base::Type>& typesMadeHere()
{
    static std::vector<Base::Type> types;
    return types;
}

/** Made here, never from a worker's values: an object whose result is not
 * all in its properties (DocumentObject::resultInProperties), which values
 * put in would leave with nothing to draw -- the rule an undo goes by. A
 * TechDraw view is one where its projection is not stored, or while it is
 * still being made; a worker, a console process, makes it inline and
 * stores it, and the view installs it as it is put in (docs/WorkerProcess.md
 * sec 39; until then every TechDraw type was made here). Then what a module
 * has made here (WorkerRecompute::makeHere). And any by type
 * name, each a prefix (RecomputeHereTypes of Preferences/Workers, words
 * separated by spaces; none by default -- "TechDraw::" for as before)
 */
bool madeHere(const DocumentObject& obj)
{
    if (!obj.resultInProperties()) {
        return true;
    }
    const auto& types = typesMadeHere();
    if (std::any_of(types.begin(), types.end(), [&obj](const Base::Type& type) {
            return obj.isDerivedFrom(type);
        })) {
        return true;
    }
    static std::string kept;
    static std::vector<std::string> prefixes;
    std::string list = App::WorkerParams::getRecomputeHereTypes();
    if (list != kept) {
        kept = list;
        prefixes.clear();
        std::istringstream words(list);
        for (std::string w; words >> w;) {
            prefixes.push_back(w);
        }
    }
    const char* type = obj.getTypeId().getName();
    for (auto& p : prefixes) {
        if (std::strncmp(type, p.c_str(), p.size()) == 0) {
            return true;
        }
    }
    return false;
}

double now()
{
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

void putSize(std::ostream& out, std::uint64_t n)
{
    out.write(reinterpret_cast<const char*>(&n), sizeof(n));
}

void putBytes(std::ostream& out, const std::string& bytes)
{
    putSize(out, bytes.size());
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

void putDouble(std::ostream& out, double v)
{
    std::uint64_t bits = 0;
    static_assert(sizeof(bits) == sizeof(v));
    std::memcpy(&bits, &v, sizeof(bits));
    putSize(out, bits);
}

bool getSize(std::istream& in, std::uint64_t& n)
{
    in.read(reinterpret_cast<char*>(&n), sizeof(n));
    return in.good();
}

bool getBytes(std::istream& in, std::string& bytes, std::uint64_t most)
{
    std::uint64_t n = 0;
    if (!getSize(in, n) || n > most) {
        return false;
    }
    bytes.resize(n);
    in.read(bytes.data(), static_cast<std::streamsize>(n));
    return in.good() || (in.eof() && static_cast<std::uint64_t>(in.gcount()) == n);
}

bool getDouble(std::istream& in, double& v)
{
    std::uint64_t bits = 0;
    if (!getSize(in, bits)) {
        return false;
    }
    std::memcpy(&v, &bits, sizeof(bits));
    return true;
}

bool writeAtomic(const std::string& name, const std::function<bool(std::ostream&)>& body)
{
    std::string part = name + ".part";
    {
        std::ofstream file(part, std::ios::binary | std::ios::trunc);
        if (!file || !body(file)) {
            file.close();
            Base::FileInfo(part).deleteFile();
            return false;
        }
        file.flush();
        if (!file) {
            file.close();
            Base::FileInfo(part).deleteFile();
            return false;
        }
    }
    Base::FileInfo(name).deleteFile();
    if (!Base::FileInfo(part).renameFile(name.c_str())) {
        Base::FileInfo(part).deleteFile();
        return false;
    }
    return true;
}

// --------------------------------------------------------------------------
// The worker's side

/** The values of a job's copy that something other than a recompute changed
 * since they were read, each as it was read: what the asking process has. Its
 * recompute writing a value the open wrote already -- the drawing a page made
 * of a view as it was restored -- changes nothing, so the Recorder is told
 * nothing, and the asking process kept the old one, up to date by its state
 * (docs/WorkerProcess.md sec 133).
 */
class AsRead
{
public:
    static AsRead& instance()
    {
        // Never destroyed: a value may hold Python's, which ends before
        static AsRead* const asRead = new AsRead;
        return *asRead;
    }

    /// A copy is about to be opened: the values of the last one are over
    void open(bool on)
    {
        opening = on;
        if (!on) {
            return;
        }
        copies.clear();
        change = GetApplication().signalBeforeChangeObject.connect(
            [this](const DocumentObject& obj, const Property& prop) { before(obj, prop); });
        gone = GetApplication().signalDeleteDocument.connect(
            [this](const Document& doc) { copies.erase(&doc); });
    }

    /// The copy, or a document it links to, has its values
    void read(const Document& doc)
    {
        if (opening) {
            copies[&doc];
        }
    }

    /// The properties of `obj` that no longer have the value read. None is
    /// kept of it from here: what it has now is what is sent
    std::vector<Property*> changed(const DocumentObject& obj)
    {
        std::vector<Property*> props;
        auto copy = copies.find(obj.getDocument());
        if (copy == copies.end()) {
            return props;
        }
        auto it = copy->second.find(obj.getID());
        if (it == copy->second.end()) {
            return props;
        }
        for (auto& [name, was] : it->second) {
            auto prop = obj.getPropertyByName(name.c_str());
            // One whose type keeps no copy of a value may have changed
            if (prop && (!was || was->getTypeId() != prop->getTypeId() || !prop->isSame(*was))) {
                props.push_back(prop);
            }
        }
        copy->second.erase(it);
        return props;
    }

    bool paused = false;  ///< a recompute writes: the Recorder notes it

    /// Paused while it lives
    struct Pause
    {
        Pause() { instance().paused = true; }
        ~Pause() { instance().paused = false; }
        Pause(const Pause&) = delete;
        Pause& operator=(const Pause&) = delete;
    };

private:
    void before(const DocumentObject& obj, const Property& prop)
    {
        const char* name = prop.getName();
        auto copy = copies.find(obj.getDocument());
        // Not an Input, which no execute() writes, nor a link: what an open
        // mends of one is the design's, mended by the other process too. Nor
        // a Python object: a Proxy says itself anew as it is restored, and
        // the other process has its own
        if (paused || !name || copy == copies.end() || !goesBack(prop)
            || prop.testStatus(Property::Input)
            || prop.isDerivedFrom(PropertyLinkBase::getClassTypeId())
            || prop.isDerivedFrom(PropertyPythonObject::getClassTypeId())) {
            return;
        }
        auto& values = copy->second;
        // Read from a row of the log, as the copy moves along it: the value
        // the asking process has now
        if (obj.getDocument()->isPerformingTransaction() || PropertyRestoreMark::isMarked(prop)) {
            if (auto it = values.find(obj.getID()); it != values.end()) {
                it->second.erase(name);
            }
            return;
        }
        auto& kept = values[obj.getID()];
        if (!kept.count(name)) {
            kept.emplace(name, std::unique_ptr<Property>(prop.copyBeforeChange()));
        }
    }

    using Values = std::map<std::string, std::unique_ptr<Property>>;
    bool opening = false;
    std::map<const Document*, std::map<long, Values>> copies;
    fastsignals::scoped_connection change;
    fastsignals::scoped_connection gone;
};

/// Notes, for each object the recompute executes, what its execute() wrote
class Recorder: public RecomputeHook
{
public:
    struct Entry
    {
        DocumentObject* obj = nullptr;
        int res = 0;
        std::string error;
        double seconds = 0;
        std::vector<std::pair<DocumentObject*, Property*>> writes;
        std::map<DocumentObject*, bool> touched;  ///< the other owners, when it was over
        bool here = false;  ///< made by the other process itself: not sent
        /// The entry whose execute() ran this one, plus one; 0 for none
        std::size_t outer = 0;
        /// What of FreeCADGui or a view object it used, which the worker
        /// only stands in for (sec 72): made by the other process instead
        std::vector<std::string> faked;
        /// What it did to views, in order (JSON each), done again to the
        /// view providers where it is put in (sec 73)
        std::vector<std::string> views;
        /// The dynamic properties it removed, object and name: removed
        /// where it is put in, before its values
        std::vector<std::pair<std::string, std::string>> removed;
    };

    /// The one recording, for noteFaked(): the recompute's thread's. What
    /// another thread uses is not the executing object's -- the guest's
    /// boot, on a thread of its own while the worker waits for work
    /// (WorkerPool.cpp, BootSandbox), reads FreeCAD.GuiUp, and on a loaded
    /// box got to it during a job, which charged it to whatever object was
    /// executing then (docs/WorkerProcess.md sec 73)
    static Recorder*& active()
    {
        static thread_local Recorder* recorder = nullptr;
        return recorder;
    }

    ~Recorder() override
    {
        if (active() == this) {
            active() = nullptr;
        }
    }

    Recorder(Document& doc, std::function<void(const std::string&)> at)
        : RecomputeHook(doc)
        , doc(doc)
        , at(std::move(at))
    {
        active() = this;
        conns.emplace_back(doc.signalChangedObject.connect(
            [this](const DocumentObject& obj, const Property& prop) {
                // Each value once, with the first object that wrote it: its
                // value as the recompute leaves it is what goes back
                if (!running.empty() && !entries[running.back()].here && goesBack(prop)
                    && !addedUnsaved(obj, prop) && seen.insert(&prop).second) {
                    entries[running.back()].writes.emplace_back(
                        const_cast<DocumentObject*>(&obj), const_cast<Property*>(&prop));
                }
            }));
        // What the other process cannot be given by values: it names
        // objects and properties it has
        auto object = [this](const DocumentObject& obj) {
            if (spoiled.empty()) {
                spoiled = std::string(obj.getFullName()) + " was made or removed by the recompute";
            }
        };
        conns.emplace_back(doc.signalNewObject.connect(object));
        conns.emplace_back(doc.signalDeletedObject.connect(object));
        // One added is looked at when the recompute is over: what marks it
        // as not saved may come after it is added
        conns.emplace_back(GetApplication().signalAppendDynamicProperty.connect(
            [this](const Property& prop) {
                auto obj = freecad_cast<DocumentObject*>(prop.getContainer());
                if (obj && obj->getDocument() == &this->doc && prop.getName()) {
                    added.emplace_back(obj, prop.getName());
                }
            }));
        // One removed goes with the entry that removed it, or after them all
        // when the recompute's end removed it (Part's retained generations,
        // let go once nothing refers to them): the other process removes it
        // as well. Written before, its value is not sent -- the property is
        // gone, and its address may be the next one's
        conns.emplace_back(GetApplication().signalRemoveDynamicProperty.connect(
            [this](const Property& prop) {
                auto obj = freecad_cast<DocumentObject*>(prop.getContainer());
                if (!obj || obj->getDocument() != &this->doc || !obj->getNameInDocument()
                    || !prop.getName()) {
                    return;
                }
                if (seen.erase(&prop)) {
                    for (auto& entry : entries) {
                        auto& w = entry.writes;
                        w.erase(std::remove_if(w.begin(), w.end(),
                                               [&prop](const auto& p) { return p.second == &prop; }),
                                w.end());
                    }
                }
                if (notSaved(prop)) {
                    return;
                }
                std::pair<std::string, std::string> key(obj->getNameInDocument(), prop.getName());
                if (running.empty()) {
                    removedAfter.push_back(std::move(key));
                }
                else if (!entries[running.back()].here) {
                    entries[running.back()].removed.push_back(std::move(key));
                }
            }));
    }

    /// Whether `prop` was added in this recompute and is not saved: the other
    /// process is not told to add it (addedKept()), so has none to write
    bool addedUnsaved(const DocumentObject& obj, const Property& prop) const
    {
        return notSaved(prop) && prop.getName()
            && std::any_of(added.begin(), added.end(), [&](const auto& a) {
                   return a.first == &obj && a.second == prop.getName();
               });
    }

    /// What was made and is not what the other process has, though no
    /// execute() changed it: the copy's open had made the same. With the
    /// last execute() of its object; of one in error, no more than it wrote
    void addUntold()
    {
        for (auto it = entries.rbegin(); it != entries.rend(); ++it) {
            if (!it->obj->isAttachedToDocument()) {
                continue;
            }
            for (auto prop : AsRead::instance().changed(*it->obj)) {
                if (!it->here && !it->res && !addedUnsaved(*it->obj, *prop)
                    && seen.insert(prop).second) {
                    it->writes.emplace_back(it->obj, prop);
                }
            }
        }
    }

    /// Why the other process cannot take it in by values, empty if it can
    std::string why()
    {
        if (!spoiled.empty()) {
            return spoiled;
        }
        return {};
    }

    /// What it added that the design keeps: the other process adds them
    /// as the execute() that added them here did
    std::vector<Property*> addedKept()
    {
        std::vector<Property*> props;
        for (auto& [obj, name] : added) {
            if (!obj->isAttachedToDocument()) {
                continue;
            }
            auto prop = obj->getDynamicPropertyByName(name.c_str());
            if (prop && !notSaved(*prop)
                && std::find(props.begin(), props.end(), prop) == props.end()) {
                props.push_back(prop);
            }
        }
        return props;
    }

    /// Not made here: the other process makes it itself; or refused there,
    /// left in the error it is in there
    bool make(DocumentObject& obj, Made& made) override
    {
        if (!refused.empty() && obj.getNameInDocument()) {
            auto it = refused.find(obj.getNameInDocument());
            if (it != refused.end()) {
                made.ok = false;
                made.error = it->second;
                return true;
            }
        }
        if (!madeHere(obj)) {
            return false;
        }
        // One that others read is made here too, for them, and its values
        // not sent (entry.here): a spreadsheet, whose cells' values are not
        // saved, is read by the whole model (docs/WorkerProcess.md sec 44)
        for (auto reader : obj.getInList()) {
            if (reader && reader != &obj && reader->getDocument() == &doc) {
                // Known only here to be executed (executing()): not said, a
                // crash in it was put down to the object before it, or to
                // none, and this one executed in the asking process next
                if (at) {
                    at(obj.getNameInDocument());
                }
                return false;
            }
        }
        made.ok = true;
        ++left;
        return true;
    }

    // An execute() may recompute another object itself (a split its
    // pieces): that one is an entry of its own, made while the outer one
    // runs, and what it writes is its own
    void executing(DocumentObject& obj) override
    {
        Entry entry;
        entry.obj = &obj;
        entry.here = madeHere(obj);
        entry.outer = running.empty() ? 0 : running.back() + 1;
        // Where it is, should this process die in it (docs/WorkerProcess.md
        // sec 34). One to be made in the asking process may not be executed
        // here at all: make() says it
        if (at && !entry.here) {
            at(obj.getNameInDocument());
        }
        running.push_back(entries.size());
        entries.push_back(std::move(entry));
    }

    void executed(DocumentObject& obj, int res, double seconds) override
    {
        if (!running.empty() && entries[running.back()].obj == &obj) {
            auto& entry = entries[running.back()];
            entry.res = res;
            entry.seconds = seconds;
            // How it left the other objects it wrote: a value put in may
            // touch where the write here did not, or not where it did
            for (auto& [owner, prop] : entry.writes) {
                if (owner != &obj && owner->isAttachedToDocument()) {
                    entry.touched[owner] = owner->isTouched();
                }
            }
            if (res) {
                const char* msg = doc.getErrorDescription(&obj);
                entry.error = msg && msg[0] ? msg : "Error";
            }
            running.pop_back();
            if (at) {
                // Back in the one that recomputed it, or between objects
                at(running.empty() ? std::string()
                                   : std::string(entries[running.back()].obj->getNameInDocument()));
            }
        }
    }

    Document& doc;
    std::vector<Entry> entries;
    std::vector<std::size_t> running;  ///< the entries being executed, innermost last
    std::set<const Property*> seen;
    std::string spoiled;
    std::vector<std::pair<DocumentObject*, std::string>> added;
    /// The dynamic properties removed once no object was executing, object
    /// and name: removed where it is put in, once its recompute is over
    std::vector<std::pair<std::string, std::string>> removedAfter;
    long left = 0;  ///< objects left for the other process to make
    std::function<void(const std::string&)> at;
    /// What the other process does not execute, each with its error
    std::map<std::string, std::string> refused;
    std::vector<fastsignals::scoped_connection> conns;
};

/// The GUI's active view, asked when a job is made (setViewState)
std::function<std::string()>& viewState()
{
    static std::function<std::string()> state;
    return state;
}

/// An object's request for one job, asked when the job is made, and given
/// to the object in the worker (setJobHints)
std::function<std::string(const DocumentObject&)>& jobHint()
{
    static std::function<std::string(const DocumentObject&)> hint;
    return hint;
}

std::function<void(DocumentObject&, const std::string&)>& takeJobHint()
{
    static std::function<void(DocumentObject&, const std::string&)> take;
    return take;
}

/// How a job taken back for a fake says so, and that the code is the
/// install's (docs/WorkerProcess.md sec 72, 73)
constexpr const char* FakedPrefix = "a stand-in was used: ";
constexpr const char* BuiltInSuffix = " [built-in]";

/// Whose code an object's recompute is: its Python class, and whether it is
/// the install's (freecad.worker_gui.origin); an object with no proxy is
/// its C++ type's, the install's
std::pair<std::string, bool> codeOf(const DocumentObject& obj)
{
    Base::PyGILStateLocker lock;
    try {
        auto proxy = freecad_cast<PropertyPythonObject*>(obj.getPropertyByName("Proxy"));
        Py::Object value = proxy ? proxy->getValue() : Py::None();
        if (!value.isNone()) {
            Py::Module gui(PyImport_ImportModule("freecad.worker_gui"), true);
            Py::Callable origin(gui.getAttr("origin"));
            Py::Tuple args(1);
            args.setItem(0, value);
            Py::Tuple answer(origin.apply(args));
            return {Py::String(answer[0]).as_std_string(), Py::Boolean(answer[1]).isTrue()};
        }
    }
    catch (Py::Exception&) {
        Base::PyException e;
        e.ReportException();
    }
    return {obj.getTypeId().getName(), true};
}

WorkerPool::Reply unfit(const std::string& why)
{
    WorkerPool::Reply reply;
    reply.ok = false;
    reply.unfit = true;
    reply.error = why;
    return reply;
}

/// In a worker: what its copy made in the jobs of one recompute so far,
/// nothing changing the copy between them (register 444)
struct MadeInRun
{
    const Document* doc = nullptr;
    std::uint64_t run = 0;
    std::uint64_t copyEvent = 0;  ///< WorkerPool::Request::copyEvent of the last
    std::set<std::string> names;
};

MadeInRun& madeInRun()
{
    static MadeInRun made;
    return made;
}

/// In a worker: recompute what the job names, and write what each object's
/// execute() wrote into the pool's file
WorkerPool::Reply makeRecompute(const WorkerPool::Request& request)
{
    WorkerPool::Reply reply;
    Document* doc = request.document;
    if (!doc) {
        return unfit("no copy of the document");
    }
    json inputs = json::parse(request.inputs, nullptr, false);
    std::vector<DocumentObject*> objs;
    auto names = inputs.find("objects");
    if (names != inputs.end() && names->is_array()) {
        for (auto& item : *names) {
            if (!item.is_string()) {
                continue;
            }
            auto name = item.get<std::string>();
            auto obj = doc->getObject(name.c_str());
            if (!obj) {
                return unfit("no " + name + " in the copy");
            }
            objs.push_back(obj);
        }
    }
    std::map<std::string, std::string> display;
    auto hints = inputs.find("display");
    if (hints != inputs.end() && hints->is_object()) {
        for (auto& [name, hint] : hints->items()) {
            if (hint.is_string()) {
                display[name] = hint.get<std::string>();
            }
        }
    }
    // The asking process's table spelling digests where the copy's counts
    // ids: an old file whose migration its user accepted, switched just
    // before the recompute was asked for -- nothing in the log says so. The
    // copy switched too, its names are spelt as the asking process would
    // spell them (docs/WorkerProcess.md sec 85)
    auto spelling = inputs.find("contentIds");
    if (spelling != inputs.end() && spelling->is_boolean() && spelling->get<bool>()) {
        auto hasher = doc->getStringHasher();
        if (hasher && !hasher->getContentIds()) {
            doc->spellNamesByContent();
        }
    }
    // What the asking process has to recompute: an object it marked to be
    // recomputed (enforceRecompute) has nothing in the log that says so
    // (docs/WorkerProcess.md sec 31)
    // Marked as it is marked there: forced (enforceRecompute, or in error)
    // or only to be looked at because what it depends on changed, which the
    // recompute's skip rule may pass over -- with the properties touched
    // there, not all of them, as the copy restores an object written touched.
    // Forced here as well, the worker made what that process skips, and its
    // value, put in, differed from a recompute there (sec 111). A job from a
    // process that does not say which is forced throughout, as before
    std::set<std::string> forced;
    auto force = inputs.find("forced");
    const bool saysForced = force != inputs.end() && force->is_array();
    if (saysForced) {
        for (auto& item : *force) {
            if (item.is_string()) {
                forced.insert(item.get<std::string>());
            }
        }
    }
    // Of those marked, the ones that process only passes for what reads them:
    // a copy opened from the file holds a box saved moved as one to be made,
    // every property of it touched (sec 118)
    std::set<std::string> passed;
    if (auto p = inputs.find("passed"); p != inputs.end() && p->is_array()) {
        for (auto& item : *p) {
            if (item.is_string()) {
                passed.insert(item.get<std::string>());
            }
        }
    }
    json touchedProps = json::object();
    if (auto t = inputs.find("touchedProperties"); t != inputs.end() && t->is_object()) {
        touchedProps = *t;
    }
    // What this copy made in an earlier part of the same recompute, held
    // since as made: this job the next of the copy, no open, no row of the
    // log, no other job between. Kept again only once this job ends well.
    // A row between two jobs of one recompute is not met from outside: a
    // change of what a part reads drops the parts that read it, and the
    // recompute waits for the next one, another run; a change of what no
    // part reads leaves the parts at the version they were made for, and
    // the copy is not moved to it before the next part. The clear on any
    // move along the rows is kept all the same: a stale make held as made
    // is the bug, making again is cheap (register 444)
    MadeInRun& ownMade = madeInRun();
    std::uint64_t run = 0;
    if (auto r = inputs.find("run"); r != inputs.end() && r->is_number_unsigned()) {
        run = r->get<std::uint64_t>();
    }
    std::set<std::string> madeBefore;
    if (run && ownMade.run == run && ownMade.doc == doc && request.copyEvent
        && request.copyEvent == ownMade.copyEvent + 1) {
        madeBefore = std::move(ownMade.names);
    }
    ownMade = MadeInRun();
    auto marked = inputs.find("touched");
    if (marked != inputs.end() && marked->is_array()) {
        for (auto& item : *marked) {
            if (auto obj = item.is_string() ? doc->getObject(item.get<std::string>().c_str())
                                            : nullptr) {
                if (!saysForced || forced.count(obj->getNameInDocument())) {
                    if (!obj->isRecomputeEnforced()) {
                        obj->enforceRecompute();
                    }
                }
                else {
                    std::set<std::string> there;
                    auto props = touchedProps.find(obj->getNameInDocument());
                    if (props != touchedProps.end() && props->is_array()) {
                        for (auto& name : *props) {
                            if (name.is_string()) {
                                there.insert(name.get<std::string>());
                            }
                        }
                    }
                    // Both ways: a property touched there that the copy holds
                    // clean -- touched by a write no row of the log and no
                    // file carries (a transient one, a quiet one), as a group's
                    // _GroupTouched by its child's showing -- is marked so
                    // here. The mark alone: no change is made again, nothing
                    // is told. Held clean as this copy made it, in an earlier
                    // part of this recompute, it is not marked: the one reason
                    // a property named may be clean here (register 444)
                    const bool heldAsMade = madeBefore.count(obj->getNameInDocument()) != 0;
                    std::vector<Property*> list;
                    obj->getPropertyList(list);
                    for (auto prop : list) {
                        const bool named = there.count(prop->getName()) != 0;
                        if (prop->isTouched() && !named) {
                            prop->purgeTouched();
                        }
                        else if (!prop->isTouched() && named && heldAsMade) {
                            FC_LOG(obj->getFullName() << "." << prop->getName()
                                                      << ": touched there, made by the copy in "
                                                         "this recompute");
                        }
                        else if (!prop->isTouched() && named) {
                            FC_LOG(obj->getFullName() << "." << prop->getName()
                                                      << ": touched there, marked so in the copy");
                            // Not setStatus(Touched), which is touch()
                            prop->setStatus(Property::StatusBits().set(Property::Touched), true);
                        }
                    }
                    obj->setStatus(ObjectStatus::Enforce,
                                   passed.count(obj->getNameInDocument()) == 0);
                }
            }
        }
    }
    long touched = 0;
    for (auto obj : doc->getObjects()) {
        if (obj->mustRecompute()) {
            ++touched;
        }
    }
    // What of the job the copy would run, brought to the row (register 437)
    json wouldRunThere = json::array();
    for (auto obj : objs) {
        if (obj && obj->isAttachedToDocument() && wouldRun(*obj)) {
            wouldRunThere.push_back(obj->getNameInDocument());
        }
    }
    // What the other process gave so far: counted on from here as it would
    // count on, the numbers given told back (docs/WorkerProcess.md sec 36)
    auto given = inputs.find("numbers");
    if (given != inputs.end() && given->is_object()) {
        for (auto& [name, counts] : given->items()) {
            auto obj = doc->getObject(name.c_str());
            if (!obj || !counts.is_array()) {
                continue;
            }
            for (auto& c : counts) {
                if (c.is_array() && c.size() == 2) {
                    doc->noteGivenNumber(*obj, c[0].get<int>(), c[1].get<long>());
                }
            }
        }
    }
    RecomputeHook::Minting minting;
    const double began = now();
    Recorder recorder(*doc, request.at);
    auto refusedIn = inputs.find("refused");
    if (refusedIn != inputs.end() && refusedIn->is_object()) {
        for (auto& [name, why] : refusedIn->items()) {
            if (why.is_string()) {
                recorder.refused[name] = why.get<std::string>();
            }
        }
    }
    // The asking process's active view, for an execute that reads it (sec 73)
    {
        auto view = inputs.find("view");
        Base::PyGILStateLocker lock;
        try {
            Py::Dict modules(PyImport_GetModuleDict());
            if (modules.hasKey("freecad.worker_gui")) {
                Py::Object gui(modules.getItem("freecad.worker_gui"));
                Py::Callable set(gui.getAttr("set_active_view"));
                Py::Tuple args(1);
                args.setItem(0, Py::String(view != inputs.end() ? view->dump() : "{}"));
                set.apply(args);
            }
        }
        catch (Py::Exception&) {
            Base::PyException e;
            e.ReportException();
        }
    }
    // What each object was asked beside its values, for this job only
    // (setJobHints): given before the recompute, taken back after it
    std::vector<DocumentObject*> hinted;
    if (auto& take = takeJobHint()) {
        auto asked = inputs.find("hints");
        if (asked != inputs.end() && asked->is_object()) {
            for (auto& [name, hint] : asked->items()) {
                auto obj = doc->getObject(name.c_str());
                if (obj && hint.is_string()) {
                    take(*obj, hint.get<std::string>());
                    hinted.push_back(obj);
                }
            }
        }
    }
    std::set<DocumentObject*> dueBefore(objs.begin(), objs.end());
    for (auto obj : doc->getObjects()) {
        if (obj->isTouched()) {
            dueBefore.insert(obj);
        }
    }
    {
        AsRead::Pause pause;
        doc->recompute(objs);
    }
    recorder.addUntold();
    // Asked for by an execute() of the job, and not of the job: due there
    // too (docs/WorkerProcess.md sec 125)
    json due = json::array();
    for (auto obj : doc->getObjects()) {
        if (obj->isTouched() && !dueBefore.count(obj)) {
            due.push_back(obj->getNameInDocument());
        }
    }
    if (auto& take = takeJobHint()) {
        for (auto obj : hinted) {
            if (obj->isAttachedToDocument()) {
                take(*obj, std::string());
            }
        }
    }
    const double seconds = now() - began;
    if (auto why = recorder.why(); !why.empty()) {
        return unfit(why);
    }
    // What used a part of FreeCADGui or a view object the worker only
    // stands in for -- Ray.execute writing fp.ViewObject.LineWidth -- is
    // made by the other process itself, which has them (sec 72). Its value
    // here was made without what it asked for: one that another object of
    // the job read, or one inside another's execute(), takes the whole job
    // back. Each says whose code it is: the install's is to be made here,
    // and a test fails on it (sec 73)
    json faked = json::array();
    {
        // Each object that used one -- in any of its entries, an object may
        // be executed more than once -- its class, whether it is built-in,
        // and what it used first
        struct Faker
        {
            std::string cls;
            bool builtin = true;
            std::string used;
        };
        std::map<DocumentObject*, Faker> fakers;
        for (auto& e : recorder.entries) {
            if (!e.here && !e.faked.empty() && !fakers.count(e.obj)) {
                auto origin = codeOf(*e.obj);
                fakers[e.obj] = Faker {origin.first, origin.second, e.faked.front()};
            }
        }
        // The reply of a job taken back for a fake: said so, and whose code
        auto back = [&fakers](DocumentObject* obj, const std::string& why) {
            const Faker& f = fakers[obj];
            return unfit(std::string(FakedPrefix) + why + " (" + f.cls + ")"
                         + (f.builtin ? BuiltInSuffix : ""));
        };
        for (std::size_t i = 0; !fakers.empty() && i < recorder.entries.size(); ++i) {
            auto& e = recorder.entries[i];
            if (e.here) {
                continue;
            }
            const bool faker = fakers.count(e.obj) > 0;
            if (faker && e.outer) {
                return back(e.obj, std::string(e.obj->getFullName()) + " used "
                                       + fakers[e.obj].used + ", which a worker has not got, inside "
                                       + recorder.entries[e.outer - 1].obj->getFullName());
            }
            if (faker) {
                continue;
            }
            for (auto dep : e.obj->getOutListRecursive()) {
                if (fakers.count(dep)) {
                    return back(dep, std::string(dep->getFullName()) + " used "
                                         + fakers[dep].used + ", which a worker has not got, and "
                                         + e.obj->getFullName() + " reads it");
                }
            }
        }
        std::set<DocumentObject*> told;
        for (auto& e : recorder.entries) {
            if (e.here || !fakers.count(e.obj)) {
                continue;
            }
            for (auto& inner : recorder.entries) {
                if (inner.outer && &recorder.entries[inner.outer - 1] == &e) {
                    return back(e.obj, std::string(e.obj->getFullName()) + " used "
                                           + fakers[e.obj].used
                                           + ", which a worker has not got, and recomputed "
                                           + inner.obj->getFullName() + " itself");
                }
            }
            e.here = true;
            if (!told.insert(e.obj).second) {
                continue;  // made here once, said once
            }
            ++recorder.left;
            const Faker& f = fakers[e.obj];
            json used = json::array();
            for (auto& other : recorder.entries) {
                if (other.obj == e.obj) {
                    for (auto& u : other.faked) {
                        used.push_back(u);
                    }
                }
            }
            faked.push_back(json {{"object", e.obj->getNameInDocument()},
                                  {"label", e.obj->Label.getValue()},
                                  {"class", f.cls},
                                  {"builtin", f.builtin},
                                  {"used", used}});
        }
    }
    // What the other process makes itself is not sent. The entry each
    // inner one names as its outer is renumbered for the entries left; one
    // whose outer is made there has none, that execute() recomputing it
    // there itself (sec 46)
    {
        constexpr std::size_t gone = std::numeric_limits<std::size_t>::max();
        std::vector<std::size_t> place(recorder.entries.size(), gone);
        std::size_t kept = 0;
        for (std::size_t i = 0; i < recorder.entries.size(); ++i) {
            if (!recorder.entries[i].here) {
                place[i] = kept++;
            }
        }
        for (auto& e : recorder.entries) {
            if (e.outer) {
                const std::size_t to = place[e.outer - 1];
                e.outer = to == gone ? 0 : to + 1;
            }
        }
    }
    recorder.entries.erase(std::remove_if(recorder.entries.begin(), recorder.entries.end(),
                                          [](const Recorder::Entry& e) { return e.here; }),
                           recorder.entries.end());
    // What the objects sent did to their views, in the order they did it:
    // done again to the view providers where they are put in (sec 73)
    json views = json::array();
    for (auto& e : recorder.entries) {
        if (e.views.empty() || !e.obj->isAttachedToDocument()) {
            continue;
        }
        json ops = json::array();
        for (auto& v : e.views) {
            json op = json::parse(v, nullptr, false);
            if (!op.is_discarded()) {
                ops.push_back(std::move(op));
            }
        }
        views.push_back(json {{"object", e.obj->getNameInDocument()}, {"ops", ops}});
    }
    // The numbers objects gave things here, each from what the other
    // process had given: taken there as they are if it gave none since
    // (sec 36). Only those of an object whose values go back -- one made
    // there gives its own
    json numbers = json::array();
    for (auto& [key, count] : minting.counts) {
        const DocumentObject* obj = key.first;
        const bool sent = std::any_of(recorder.entries.begin(), recorder.entries.end(),
                                      [obj](const Recorder::Entry& e) { return e.obj == obj; });
        if (!sent || !obj->isAttachedToDocument()) {
            return unfit("the recompute gave things new numbers in "
                         + std::string(obj->getFullName()) + ", which is not sent");
        }
        numbers.push_back(json::array({obj->getNameInDocument(), key.second, count.from, count.to}));
    }
    for (auto& entry : recorder.entries) {
        if (entry.res < 0) {
            reply.ok = false;
            reply.error = "the recompute stopped at " + std::string(entry.obj->getFullName());
            return reply;
        }
    }
    // The string table the values name their strings in, for the other
    // process to read them by content if it cannot take them in by id
    std::string hash;
    auto hasher = doc->getStringHasher();
    const std::string tables = inputs.value("tables", std::string());
    if (hasher && !tables.empty()) {
        hash = hasher->contentHash();
        std::string name = tables + "/" + hash + ".table";
        if (!Base::FileInfo(name).exists()) {
            std::string bytes = hasher->saveTable();
            if (!writeAtomic(name, [&bytes](std::ostream& s) {
                    s.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
                    return bool(s);
                })) {
                reply.ok = false;
                reply.error = "cannot write " + name;
                return reply;
            }
        }
    }
    CaptureConfig config(*doc);
    config.blobs = nullptr;  // whole, in the result's own file
    config.preferBinary = true;
    sentWrites().clear();
    std::vector<std::vector<CapturedValue>> values(recorder.entries.size());
    std::vector<long> ids;
    std::size_t count = 0;
    for (std::size_t i = 0; i < recorder.entries.size(); ++i) {
        for (auto& [obj, prop] : recorder.entries[i].writes) {
            if (!obj->isAttachedToDocument()) {
                return unfit(std::string(obj->getFullName()) + " is gone");
            }
            // Meshed as the view of the other process meshes it, the mesh
            // kept with the value (docs/WorkerProcess.md sec 14)
            CapturedValue value;
            auto hint = display.find(obj->getNameInDocument());
            if (hint == display.end() || !Animation::captureForDisplay
                || !Animation::captureForDisplay(*prop, hint->second, config, value)) {
                value = captureValue(config, *prop);
            }
            if (!value.ok || !value.blobs.empty()) {
                return unfit(prop->getFullName() + " cannot be written");
            }
            ids.insert(ids.end(), value.stringIds.begin(), value.stringIds.end());
            values[i].push_back(std::move(value));
            sentWrites().emplace(obj->getNameInDocument(), prop->getName());
            ++count;
        }
    }
    const bool byId = hasher && hasher->lease();
    std::vector<StringHasher::Row> rows;
    if (byId) {
        rows = hasher->rowsOf(ids);
    }
    const std::vector<Property*> added = recorder.addedKept();
    std::size_t bytes = 0;
    bool ok = writeAtomic(request.out, [&](std::ostream& s) {
        s.write(RecomputeMagic, sizeof(RecomputeMagic));
        putBytes(s, hash);
        putDouble(s, seconds);
        putSize(s, byId ? rows.size() + 1 : 0);
        if (byId) {
            StringHasher::writeRows(s, rows);
        }
        putSize(s, added.size());
        for (auto prop : added) {
            auto obj = static_cast<DocumentObject*>(prop->getContainer());
            auto data = obj->getDynamicPropertyData(prop);
            const char* doc = prop->getDocumentation();
            putBytes(s, obj->getNameInDocument());
            putBytes(s, prop->getName());
            putBytes(s, prop->getTypeId().getName());
            putBytes(s, data.group);
            putBytes(s, doc ? doc : "");
            putSize(s, static_cast<std::uint16_t>(data.attr));
            putSize(s, data.readonly ? 1 : 0);
            putSize(s, data.hidden ? 1 : 0);
        }
        putSize(s, recorder.entries.size());
        for (std::size_t i = 0; i < recorder.entries.size(); ++i) {
            auto& entry = recorder.entries[i];
            putBytes(s, entry.obj->getNameInDocument());
            putSize(s, entry.res ? 0 : 1);
            putBytes(s, entry.error);
            putDouble(s, entry.seconds);
            putSize(s, entry.outer);
            putSize(s, entry.writes.size());
            for (std::size_t k = 0; k < entry.writes.size(); ++k) {
                auto& [obj, prop] = entry.writes[k];
                auto& value = values[i][k];
                putBytes(s, obj->getNameInDocument());
                putBytes(s, prop->getName());
                auto t = entry.touched.find(obj);
                putSize(s, t == entry.touched.end() ? 0 : (t->second ? 2 : 1));
                putBytes(s, value.fragment);
                putSize(s, value.attachments.size());
                for (auto& a : value.attachments) {
                    putBytes(s, a.name);
                    putBytes(s, a.bytes);
                }
            }
            putSize(s, entry.removed.size());
            for (auto& [object, name] : entry.removed) {
                putBytes(s, object);
                putBytes(s, name);
            }
        }
        putSize(s, recorder.removedAfter.size());
        for (auto& [object, name] : recorder.removedAfter) {
            putBytes(s, object);
            putBytes(s, name);
        }
        bytes = static_cast<std::size_t>(s.tellp());
        return bool(s);
    });
    if (!ok) {
        reply.ok = false;
        reply.error = "cannot write " + request.out;
        return reply;
    }
    reply.output = json {{"executed", recorder.entries.size()},
                         {"values", count},
                         {"bytes", bytes},
                         {"seconds", seconds},
                         {"touched", touched},
                         {"left", recorder.left},
                         {"added", added.size()},
                         {"table", hash},
                         {"byId", byId},
                         {"numbers", numbers},
                         {"faked", faked},
                         {"wouldRun", wouldRunThere},
                         {"views", views},
                         {"due", due}}
                       .dump();
    // What this job made, with what the earlier parts did, for the next
    // part of the recompute
    if (run) {
        ownMade.doc = doc;
        ownMade.run = run;
        ownMade.copyEvent = request.copyEvent;
        ownMade.names = std::move(madeBefore);
        for (auto& e : recorder.entries) {
            if (e.res == 0 && e.obj->isAttachedToDocument()) {
                ownMade.names.insert(e.obj->getNameInDocument());
            }
        }
    }
    return reply;
}

const bool registered = WorkerPool::registerKind(RecomputeKind, makeRecompute);

}  // namespace

void WorkerRecompute::openingCopy(bool on)
{
    AsRead::instance().open(on);
}

void WorkerRecompute::valuesRead(Document& doc)
{
    AsRead::instance().read(doc);
}

bool WorkerRecompute::notSaved(const Property& prop)
{
    // What execute() leaves beside the design (Prop_WorkerResult) is never
    // saved, but goes back like the rest (docs/WorkerProcess.md sec 114)
    if (prop.testStatus(Property::PropNoPersist) && prop.getContainer()
        && (prop.getContainer()->getPropertyType(&prop) & Prop_WorkerResult)) {
        return false;
    }
    return prop.testStatus(Property::Transient) || prop.testStatus(Property::PropNoPersist)
        || prop.testStatus(Property::PropTransient) || prop.testStatus(Property::Legacy);
}

void WorkerRecompute::makeHere(const Base::Type& type)
{
    auto& types = typesMadeHere();
    if (std::find(types.begin(), types.end(), type) == types.end()) {
        types.push_back(type);
    }
}

bool WorkerRecompute::sent(const std::string& obj, const std::string& prop)
{
    return sentWrites().count({obj, prop}) > 0;
}

void WorkerRecompute::noteFaked(const std::string& what)
{
    Recorder* recorder = Recorder::active();
    if (!recorder || recorder->running.empty()) {
        return;
    }
    auto& entry = recorder->entries[recorder->running.back()];
    if (entry.here || entry.faked.size() >= 4
        || std::find(entry.faked.begin(), entry.faked.end(), what) != entry.faked.end()) {
        return;
    }
    entry.faked.push_back(what);
}

void WorkerRecompute::setViewState(std::function<std::string()> state)
{
    viewState() = std::move(state);
}

void WorkerRecompute::setJobHints(std::function<std::string(const DocumentObject&)> hint,
                                  std::function<void(DocumentObject&, const std::string&)> take)
{
    jobHint() = std::move(hint);
    takeJobHint() = std::move(take);
}

void WorkerRecompute::noteViewWrite(const std::string& what)
{
    Recorder* recorder = Recorder::active();
    if (!recorder || recorder->running.empty()) {
        return;
    }
    auto& entry = recorder->entries[recorder->running.back()];
    if (!entry.here) {
        entry.views.push_back(what);
    }
}

namespace
{

// --------------------------------------------------------------------------
// This process's side

/// Makes each object of a recompute here from what a worker's execute()
/// wrote, in place of executing it
/// What each object's last recompute took, by its id, per document
/// (WorkerRecompute::expectedSeconds)
struct Times
{
    /// What the recompute of each object took in THIS process when it was
    /// last made here, its views and all: the time from the object before
    /// it (trackTimes())
    std::unordered_map<long, double> seconds;
    /// Of that, its execute() alone: without what its observers -- its
    /// views first -- took as it wrote its properties
    /// (WorkerRecompute::ObserverClock)
    std::unordered_map<long, double> executeHere;
    /// What a WORKER's execute() took over it, for one a worker made and
    /// was put in: another clock, kept apart (register 1086). It says
    /// nothing of what this process adds to an execute()
    std::unordered_map<long, double> worker;
    /// The objects whose `worker` is newer than their `seconds`
    std::unordered_set<long> workerNewer;
    std::chrono::steady_clock::time_point last;
    /// In a recompute of the document: an object recomputed on its own
    /// (Document::recomputeFeature) has no start to time it from
    bool recomputing = false;
    /// From the log's recompute records, for an object not made since
    /// (docs/WorkerProcess.md sec 30)
    std::unordered_map<long, double> recorded;
    bool read = false;
};

/// The most each object took in the recompute records of the rows that
/// lead to the document's head, the newest 2000: what an open knows of
/// them before any recompute here. A result put in from a worker records
/// its putting in, not its making; the largest of an object's records is
/// the one that made it
void readRecorded(const Document& doc, Times& slot)
{
    slot.read = true;
    TransactionLog* log = doc.getTransactionLog();
    if (!log || log->head() <= 0) {
        return;
    }
    auto take = [&slot](const std::string& script) {
        json record = json::parse(script, nullptr, false);
        if (!record.is_object()) {
            return;
        }
        for (const auto& o : record.value("objects", json::array())) {
            auto s = o.find("s");
            if (!o.is_object() || s == o.end() || !s->is_number()) {
                continue;
            }
            const long id = o.value("id", 0L);
            double& most = slot.recorded[id];
            most = std::max(most, s->get<double>());
        }
    };
    const int64_t head = log->head();
    const int64_t from = std::max<int64_t>(0, head - 2000);
    // On the GUI thread, at a worker recompute's start: never through the
    // log's store(), which first waits for every write still queued --
    // about 1 s on a large document. The rows this session made are in
    // memory; the older ones are read through a reader of their own, as
    // the log reads another process's, which takes no lock it would wait
    // for (WAL; busy, nothing more is read and what there is stands)
    std::vector<TransactionLog::TouchedRow> recent;
    const int64_t rest = log->recentRows(from, recent);
    for (const auto& row : recent) {
        if (row.kind == "recompute" && !row.script.empty()) {
            take(row.script);
        }
    }
    if (rest <= 0 || log->path().empty() || !Base::FileInfo(log->path()).exists()) {
        return;
    }
    try {
        auto reader = TransactionStore::openSQLiteReader(log->path(), 0);
        for (const auto& t : reader->chain(rest, from)) {
            if (t.kind == "recompute" && !t.script.empty()) {
                take(t.script);
            }
        }
    }
    catch (Base::Exception& e) {
        FC_LOG(doc.getName() << ": the recompute records not read: " << e.what());
    }
}

std::map<const Document*, Times>& times()
{
    static std::map<const Document*, Times> map;
    return map;
}

/** What the recompute of the object `id` would take in this process, as
 * far as is known (WorkerRecompute::expectedSeconds). What it took here
 * when it was last made here, while that is the newest. Made by a worker
 * since: the worker's execute(), and what this process added to its own
 * execute() the last time -- its views and all. That keeps what costs here
 * and not in execute() at what it costs here, follows an object that got
 * slow, and lets one that got fast be made here again. Never made here:
 * the worker's execute() alone, then the log's records (sec 30).
 */
bool hereSeconds(const Times& slot, long id, double& seconds)
{
    auto here = slot.seconds.find(id);
    auto worker = slot.worker.find(id);
    const bool workerNewer = worker != slot.worker.end() && slot.workerNewer.count(id);
    if (here != slot.seconds.end() && !workerNewer) {
        seconds = here->second;
        return true;
    }
    if (worker != slot.worker.end()) {
        seconds = worker->second;
        if (here != slot.seconds.end()) {
            auto execute = slot.executeHere.find(id);
            if (execute != slot.executeHere.end()) {
                seconds += std::max(0.0, here->second - execute->second);
            }
            else {
                // what of it was execute() is not known: the larger
                seconds = std::max(seconds, here->second);
            }
        }
        return true;
    }
    if (auto recorded = slot.recorded.find(id); recorded != slot.recorded.end()) {
        seconds = recorded->second;
        return true;
    }
    return false;
}

/// What the object's execute() takes in a worker, as far as is known: what
/// the splits weigh (secs 42, 44). A worker's own measure first
bool workerSeconds(const Times& slot, long id, double& seconds)
{
    if (auto worker = slot.worker.find(id);
        worker != slot.worker.end() && slot.workerNewer.count(id)) {
        seconds = worker->second;
        return true;
    }
    if (auto execute = slot.executeHere.find(id); execute != slot.executeHere.end()) {
        seconds = execute->second;
        return true;
    }
    if (auto here = slot.seconds.find(id); here != slot.seconds.end()) {
        seconds = here->second;
        return true;
    }
    if (auto worker = slot.worker.find(id); worker != slot.worker.end()) {
        seconds = worker->second;
        return true;
    }
    if (auto recorded = slot.recorded.find(id); recorded != slot.recorded.end()) {
        seconds = recorded->second;
        return true;
    }
    return false;
}

bool refuseCrashed(const DocumentObject& obj, std::string& why);

class Supplier: public RecomputeHook
{
public:
    struct Value
    {
        std::string object;
        std::string prop;
        /// Of a value of another object: 1 it was left clean, 2 touched
        std::uint64_t left = 0;
        CapturedValue value;
    };
    struct Entry
    {
        bool ok = true;
        std::string error;
        double seconds = 0;
        std::vector<Value> values;
        /// What its execute() recomputed itself, in order: a TechDraw view
        /// its dimensions. Not reached by this process's recompute when the
        /// outer one is put in rather than executed (docs/WorkerProcess.md
        /// sec 46)
        std::vector<std::string> inner;
        /// The dynamic properties its execute() removed, object and name
        std::vector<std::pair<std::string, std::string>> removed;
    };
    struct Added
    {
        std::string type;
        std::string group;
        std::string doc;
        short attr = 0;
        bool readonly = false;
        bool hidden = false;
    };

    explicit Supplier(Document& doc)
        : RecomputeHook(doc)
        , doc(doc)
        // A test's fault (docs/WorkerProcess.md sec 81): read once, here
        , fault(App::WorkerParams::getPutInFault())
    {}

    /// Read a worker's file; false, `why` set, when it does not read
    bool read(const std::string& file, const std::string& tables, std::string& why)
    {
        Base::FileInfo info(file);
        std::ifstream in(file, std::ios::binary);
        if (!in) {
            why = "cannot read " + file;
            return false;
        }
        bytes = static_cast<std::size_t>(info.size());
        const std::uint64_t most = bytes;
        char magic[sizeof(RecomputeMagic)];
        in.read(magic, sizeof(magic));
        if (in && fault == OlderFormatFault) {
            // a test's: the result of a worker of the build before
            magic[sizeof(magic) - 1] = RecomputeMagic[sizeof(magic) - 1] - 1;
        }
        // A worker is this build's own program; one of another build -- an
        // older one left running, a mixed install -- writes its result in
        // another format: refused with both said, never read as this one
        // (docs/WorkerProcess.md sec 101)
        const std::size_t family = sizeof(magic) - 2;
        if (in && std::memcmp(magic, RecomputeMagic, family) == 0
            && std::memcmp(magic, RecomputeMagic, sizeof(magic)) != 0) {
            why = "made by a worker of another build: its result is "
                + std::string(magic, sizeof(magic)) + ", this build reads "
                + std::string(RecomputeMagic, sizeof(RecomputeMagic));
            return false;
        }
        std::string hash;
        std::uint64_t rowCount = 0;
        if (!in || std::memcmp(magic, RecomputeMagic, sizeof(magic)) != 0
            || !getBytes(in, hash, most) || !getDouble(in, seconds)
            || !getSize(in, rowCount) || rowCount > most) {
            why = "not a worker's recompute";
            return false;
        }
        if (rowCount) {
            byId = true;
            if (!StringHasher::readRows(in, rows, most) || rows.size() != rowCount - 1) {
                why = "its strings do not read";
                return false;
            }
        }
        std::uint64_t addedCount = 0;
        if (!getSize(in, addedCount) || addedCount > most) {
            why = "its properties do not read";
            return false;
        }
        for (std::uint64_t i = 0; i < addedCount; ++i) {
            Added a;
            std::string object;
            std::string name;
            std::uint64_t attr = 0;
            std::uint64_t ro = 0;
            std::uint64_t hidden = 0;
            if (!getBytes(in, object, most) || !getBytes(in, name, most)
                || !getBytes(in, a.type, most) || !getBytes(in, a.group, most)
                || !getBytes(in, a.doc, most) || !getSize(in, attr) || !getSize(in, ro)
                || !getSize(in, hidden)) {
                why = "its properties do not read";
                return false;
            }
            a.attr = static_cast<short>(attr);
            a.readonly = ro != 0;
            a.hidden = hidden != 0;
            added[object + "." + name] = std::move(a);
        }
        if (!hash.empty()) {
            std::ifstream t(tables + "/" + hash + ".table", std::ios::binary);
            if (t) {
                table = StringHasherRef(new StringHasher);
                try {
                    table->restoreTable(t);
                }
                catch (Base::Exception& e) {
                    table = StringHasherRef();
                }
            }
        }
        std::uint64_t n = 0;
        if (!getSize(in, n) || n > most) {
            why = "its objects do not read";
            return false;
        }
        std::string name;
        // In the file's order, which an entry's outer one is told by
        std::vector<std::pair<std::string, Entry>> read;
        for (std::uint64_t i = 0; i < n; ++i) {
            Entry entry;
            std::uint64_t ok = 0;
            std::uint64_t k = 0;
            std::uint64_t outer = 0;
            if (!getBytes(in, name, most) || !getSize(in, ok) || !getBytes(in, entry.error, most)
                || !getDouble(in, entry.seconds) || !getSize(in, outer) || outer > i
                || !getSize(in, k) || k > most) {
                why = "its objects do not read";
                return false;
            }
            if (outer) {
                read[outer - 1].second.inner.push_back(name);
            }
            entry.ok = ok != 0;
            entry.values.resize(k);
            for (auto& v : entry.values) {
                std::uint64_t attachments = 0;
                if (!getBytes(in, v.object, most) || !getBytes(in, v.prop, most)
                    || !getSize(in, v.left) || !getBytes(in, v.value.fragment, most) || !getSize(in, attachments)
                    || attachments > most) {
                    why = "its values do not read";
                    return false;
                }
                v.value.attachments.resize(attachments);
                for (auto& a : v.value.attachments) {
                    if (!getBytes(in, a.name, most) || !getBytes(in, a.bytes, most)) {
                        why = "its values do not read";
                        return false;
                    }
                }
                v.value.ok = true;
            }
            if (!readRemoved(in, most, entry.removed)) {
                why = "its properties do not read";
                return false;
            }
            read.emplace_back(name, std::move(entry));
        }
        if (!readRemoved(in, most, removedAfter)) {
            why = "its properties do not read";
            return false;
        }
        for (auto& [object, entry] : read) {
            entries[object].push_back(std::move(entry));
            ++count;
        }
        return true;
    }

    static bool readRemoved(std::istream& in,
                            std::uint64_t most,
                            std::vector<std::pair<std::string, std::string>>& removed)
    {
        std::uint64_t n = 0;
        if (!getSize(in, n) || n > most) {
            return false;
        }
        removed.resize(n);
        for (auto& [object, name] : removed) {
            if (!getBytes(in, object, most) || !getBytes(in, name, most)) {
                return false;
            }
        }
        return true;
    }

    /// Remove what a worker's recompute removed, `object` `name`: one
    /// already gone is the same -- this process's own recompute may have let
    /// it go. False if it names what is not a dynamic property here
    bool remove(const std::string& object, const std::string& name)
    {
        auto owner = doc.getObject(object.c_str());
        if (!owner) {
            return false;
        }
        if (owner->getDynamicPropertyByName(name.c_str())) {
            owner->removeDynamicProperty(name.c_str());
            ++propertiesRemoved;
            return true;
        }
        return !owner->getPropertyByName(name.c_str());
    }

    /// Once the recompute is over: what the worker's removed once no object
    /// was executing -- Part's retained generations, let go by its
    /// reconcile when nothing refers to them any more. The worker's end
    /// state only where all was put in: with an object executed here, what
    /// refers to what is this process's own, and its reconcile decides.
    /// Each that is not here is a warning, the values in already
    void removeAfter()
    {
        if (executedHere) {
            if (!removedAfter.empty()) {
                FC_LOG(doc.getName() << ": " << removedAfter.size()
                                     << " properties a worker's recompute removed left to this "
                                        "process, which executed some itself");
            }
            removedAfter.clear();
            return;
        }
        for (auto& [object, name] : removedAfter) {
            if (!remove(object, name)) {
                FC_WARN(doc.getName() << ": a worker's recompute removed " << object << "."
                                      << name << ", which is not a dynamic property here");
            }
        }
        removedAfter.clear();
    }

    /// Before the recompute: its strings under their ids, or else read by
    /// content from the worker's table while it runs
    bool takeStrings(std::string& why)
    {
        auto hasher = doc.getStringHasher();
        if (byId && hasher && hasher->takeRows(rows, &why)) {
            takenById = true;
            return true;
        }
        if (!table) {
            if (why.empty()) {
                why = "the worker's string table is not there";
            }
            return false;
        }
        if (byId) {
            FC_LOG(doc.getName() << ": a worker's recompute read by content: " << why);
            byContentWhy = why;
        }
        else {
            byContentWhy = "the worker sent no rows";
        }
        strings = std::make_unique<RestoreStrings>(table, hasher);
        return true;
    }

    /// The names `other` made that this one did not: what another part
    /// adds (docs/WorkerProcess.md secs 42, 44). What both made -- what
    /// both parts read -- is this one's
    std::set<std::string> addsOf(const Supplier& other) const
    {
        std::set<std::string> names;
        for (auto& [name, list] : other.entries) {
            auto it = entries.find(name);
            if (!list.empty() && (it == entries.end() || it->second.empty())) {
                names.insert(name);
            }
        }
        return names;
    }

    /// Take in another part's objects, `names` of addsOf(), the part
    /// `index` of the split: its strings were taken in under their ids
    /// (takeRows) before
    void merge(Supplier& other, const std::set<std::string>& names, std::size_t index)
    {
        for (auto& name : names) {
            auto& list = other.entries[name];
            count += static_cast<long>(list.size());
            entries[name] = std::move(list);
            part[name] = index;
        }
        for (auto& [key, a] : other.added) {
            added.emplace(key, a);
        }
        removedAfter.insert(removedAfter.end(), other.removedAfter.begin(),
                            other.removedAfter.end());
        bytes += other.bytes;
        seconds = std::max(seconds, other.seconds);
    }

    void executing(DocumentObject& obj) override
    {
        answered.erase(&obj);  // a new recompute of it takes its next entry
    }

    /// What it took: the worker's execute() for one made from its values,
    /// kept as the worker's -- written over what the object took here, an
    /// edit of what costs here and not in execute() went to a worker, was
    /// then expected to take nothing and made here, and so on in turns
    /// (register 1086); this process's for one executed here
    void executed(DocumentObject& obj, int res, double took) override
    {
        (void)res;
        auto it = answered.find(&obj);
        const bool supplied = it != answered.end() && it->second.first;
        Times& slot = times()[&doc];
        const long id = obj.getID();
        if (supplied) {
            slot.worker[id] = it->second.second.seconds;
            slot.workerNewer.insert(id);
        }
        else {
            // Executed here inside a put-in: its execute() with what its
            // observers took in it, as it was noted before. How much of
            // that was the execute() alone is not told apart here
            slot.seconds[id] = took;
            slot.executeHere.erase(id);
            slot.workerNewer.erase(id);
        }
        // Workers/PutInFault, a test's: once the object it names is put in,
        // what a put-in that is not the user's abort meets -- a
        // std::exception out of the recompute's own code, between two
        // objects, where Document::recompute() catches only an abort and
        // Base::Exception (a bad_alloc, a JSON error).  Never set by the
        // application
        if (supplied && !fault.empty() && fault == obj.getNameInDocument()) {
            throw std::runtime_error("a fault put in by Workers/PutInFault after "
                                     + fault);
        }
    }

    bool make(DocumentObject& obj, Made& made) override
    {
        // Only inside the recompute it was made for. One borrowed by a
        // recompute that threw -- the user's abort -- still stands, as that
        // recompute never said it was over: an object recomputed by itself
        // after it (a task panel's preview) is executed, not given values
        // made from what it read before
        if (!doc.testStatus(Document::Recomputing)) {
            return false;
        }
        // Its class retrying the execute within the one recompute of it (a
        // Part feature on copies of its inputs): the answer it was given
        auto again = answered.find(&obj);
        if (again != answered.end()) {
            made = again->second.second;
            return again->second.first;
        }
        Made got;
        const bool supplied = supply(obj, got);
        answered[&obj] = {supplied, got};
        if (supplied) {
            fromWorker.insert(obj.getNameInDocument());
        }
        made = got;
        return supplied;
    }

    bool supply(DocumentObject& obj, Made& made)
    {
        // What crashed a worker is not executed here, nor in a put-in: one
        // half of a split recompute is put in when the other died over it
        // (sec 34, 42)
        std::string crash;
        if (refuseCrashed(obj, crash)) {
            made.ok = false;
            made.error = crash;
            return true;
        }
        if (madeHere(obj)) {
            ++madeByType;
            return false;  // executed here, as it must be
        }
        if (joined.count(obj.getNameInDocument())) {
            ++joinedHere;
            return false;  // a join of the parts, made here as was meant
        }
        auto it = entries.find(obj.getNameInDocument());
        if (it == entries.end() || it->second.empty()) {
            noteHere(obj);
            return false;
        }
        Entry entry = std::move(it->second.front());
        it->second.pop_front();
        // The other objects it writes, clean before: left as the worker's
        // execute() left them, not as putting the value in leaves them
        std::map<DocumentObject*, bool> others;
        for (auto& v : entry.values) {
            if (v.left && v.object != obj.getNameInDocument()) {
                auto owner = doc.getObject(v.object.c_str());
                if (owner && !owner->isTouched()) {
                    others[owner] = v.left == 2;
                }
            }
        }
        try {
            PuttingIn checked;
            RestoreBatch batch;
            // What its execute() removed there, before what it wrote: a
            // property removed and added again is written as the one added
            for (auto& [object, name] : entry.removed) {
                if (!remove(object, name)) {
                    FC_WARN(doc.getName() << ": a worker's recompute removed " << object << "."
                                          << name << ", which is not a dynamic property here");
                    noteHere(obj);
                    return false;  // executed here, which removes it as it does
                }
            }
            for (auto& v : entry.values) {
                auto owner = doc.getObject(v.object.c_str());
                auto prop = owner ? owner->getPropertyByName(v.prop.c_str()) : nullptr;
                if (!prop && owner) {
                    // Added by the execute() there: added here as it did
                    auto a = added.find(v.object + "." + v.prop);
                    if (a != added.end()) {
                        prop = owner->addDynamicProperty(
                            a->second.type.c_str(), v.prop.c_str(), a->second.group.c_str(),
                            a->second.doc.c_str(), a->second.attr, a->second.readonly,
                            a->second.hidden);
                        if (prop) {
                            ++propertiesAdded;
                        }
                    }
                }
                if (!prop) {
                    FC_WARN(doc.getName() << ": a worker's recompute names " << v.object << "."
                                          << v.prop << ", which is not here");
                    noteHere(obj);
                    return false;  // executed here, which writes it all again
                }
                restoreValue(*prop, v.value);
                // A link the worker brought up to date for this change of
                // its target: not again here, once the target's shape is in
                // (linkPutIn())
                if (prop->isDerivedFrom<PropertyLinkBase>()) {
                    linksPutIn.emplace(owner->getID(), v.prop);
                }
            }
            batch.finish();
            for (auto& [owner, touched] : others) {
                if (!owner->isAttachedToDocument() || owner->isTouched() == touched) {
                    continue;
                }
                if (touched) {
                    owner->touch();
                }
                else {
                    owner->purgeTouched();
                }
                ++touchSet;
            }
        }
        catch (Base::Exception& e) {
            FC_WARN(obj.getFullName() << ": a worker's value not put in: " << e.what());
            noteHere(obj);
            return false;
        }
        made.ok = entry.ok;
        made.error = entry.error;
        made.seconds = entry.seconds;
        ++supplied;
        // What its execute() recomputed there, recomputed here in turn as
        // its execute() would have: each from its own entry, or executed
        // here where it must be. A TechDraw view's dimensions, otherwise
        // never reached -- they are not touched -- and left measuring the
        // view as it was (docs/WorkerProcess.md sec 46)
        for (auto& name : entry.inner) {
            auto inner = doc.getObject(name.c_str());
            if (inner && inner->isAttachedToDocument()) {
                // as the view asks it: an object none of whose inputs is
                // touched is otherwise skipped. And as the view holds it,
                // with no touch of its own: a dimension asked by a view
                // whose making failed is in error, not marked, on every
                // route -- marked here, the scanner's Dimension005 ended
                // touched by a worker and not in process (sec 99)
                Base::ObjectStatusLocker<ObjectStatus, DocumentObject> asked(
                    ObjectStatus::NoTouch, inner);
                inner->enforceRecompute();
                inner->recomputeFeature();
                ++innerMade;
            }
        }
        return true;
    }

    /// What make() said of each object in its current recompute
    std::map<const DocumentObject*, std::pair<bool, Made>> answered;

    bool hasResult(const DocumentObject& obj) const override
    {
        // As supply() would answer it: what is made here, as it must be or
        // as a join of the parts, has no result waiting; what crashed a
        // worker has its refusal
        if (!obj.isAttachedToDocument() || madeHere(obj)
            || joined.count(obj.getNameInDocument())) {
            return false;
        }
        std::string crash;
        if (refuseCrashed(obj, crash)) {
            return true;
        }
        auto it = entries.find(obj.getNameInDocument());
        return it != entries.end() && !it->second.empty();
    }

    bool wasPutIn(const DocumentObject& obj) const override
    {
        auto it = answered.find(&obj);
        return it != answered.end() && it->second.first;
    }

    bool linkPutIn(const PropertyLinkBase& prop) const override
    {
        // Only inside the recompute it put them in, as make(): one that
        // threw leaves this installed, and a shape changed outside a
        // recompute after it (an object recomputed by itself) updates them
        if (!doc.testStatus(Document::Recomputing)) {
            return false;
        }
        auto owner = dynamic_cast<const DocumentObject*>(prop.getContainer());
        return owner && owner->isAttachedToDocument() && prop.getName()
            && linksPutIn.count({owner->getID(), prop.getName()});
    }

    void noteHere(const DocumentObject& obj)
    {
        FC_LOG(obj.getFullName() << ": not made by the worker, executed here");
        ++executedHere;
        if (hereNames.size() < 20) {
            hereNames.emplace_back(obj.getNameInDocument());
        }
    }

    long unused() const
    {
        long n = 0;
        for (auto& [name, list] : entries) {
            // One that carries nothing is no object made there: an object
            // whose recompute came to no execute() here (a link's element)
            for (auto& e : list) {
                n += !e.values.empty() || !e.ok ? 1 : 0;
            }
        }
        return n;
    }

    Document& doc;
    std::unordered_map<std::string, std::deque<Entry>> entries;
    std::map<std::string, Added> added;  ///< by object.property
    long propertiesAdded = 0;
    /// What the worker's recompute removed once no object was executing
    std::vector<std::pair<std::string, std::string>> removedAfter;
    long propertiesRemoved = 0;
    std::vector<StringHasher::Row> rows;
    bool byId = false;
    bool takenById = false;
    std::string byContentWhy;
    StringHasherRef table;
    std::unique_ptr<RestoreStrings> strings;
    double seconds = 0;
    std::size_t bytes = 0;
    long count = 0;
    long supplied = 0;
    long innerMade = 0;  ///< recomputed after their outer one (sec 46)
    long executedHere = 0;
    std::vector<std::string> hereNames;
    long touchSet = 0;
    /// Made from the worker's values, by name: what the worker holds as
    /// they were put in (docs/WorkerProcess.md sec 29)
    std::set<std::string> fromWorker;
    /// The links put in, their object's id (not its name, which an object
    /// added in its place could carry) and property name, in this recompute
    /// (linkPutIn())
    std::set<std::pair<long, std::string>> linksPutIn;
    /// Workers/PutInFault: the object after whose put-in it throws, a test's
    const std::string fault;
    long madeByType = 0;  ///< executed here by their type (madeHere())
    /// A split one's joins, sent to no worker: made here (sec 59)
    std::set<std::string> joined;
    long joinedHere = 0;
    /// Of a split recompute, the part each object's values came from;
    /// one not here is the first's
    std::map<std::string, std::size_t> part;

    std::size_t partOf(const std::string& name) const
    {
        auto it = part.find(name);
        return it == part.end() ? 0 : it->second;
    }
};

struct State
{
    explicit State(Document& doc)
        : doc(doc)
        , tag(std::string("recompute:") + doc.getName())
    {}

    Document& doc;
    std::string tag;
    /// Which recompute its jobs are: one number for each start(), never
    /// given twice in this process. A worker knows by it that two jobs are
    /// parts of one recompute (register 444)
    std::uint64_t run = 0;
    std::vector<std::string> names;  ///< what it recomputes
    /// Of a split one, the joins: in no part, made here as the parts are put
    /// in (docs/WorkerProcess.md sec 59)
    std::set<std::string> joined;
    std::string tables;
    bool applying = false;
    bool timer = false;
    /// start() was told to force: the put-in is a forced recompute, which a
    /// document that skips recomputes does not turn away
    bool forced = false;
    /// A recompute of part of the document run here took the result and
    /// left objects it was made for touched: handed over again once the
    /// document is free (sec 75)
    bool again = false;
    /// A part was dropped by a change that was no edit (WorkerPool::NotAnEdit):
    /// once nothing of it is with the workers or waiting to be put in, it is
    /// handed over again -- once; dropped so again, its client is told it
    /// failed and makes it in process (docs/WorkerProcess.md sec 92)
    bool redo = false;
    bool retried = false;
    /// The whole document's, not of objects named by the client; and what a
    /// put-in of one left due was handed over after it (sec 125): once
    bool whole = false;
    bool followed = false;
    /// start() called by startAgain(), not by a client
    bool startingAgain = false;
    /// start() called by handOverRisky(): what it reaches crashed a worker
    /// before, so a death over it is not tried again (WorkerPool::Job::once)
    bool handingOver = false;
    /// The last reason a recompute was not handed over for a class this
    /// process could not make: said once, not at each recompute (sec 93)
    std::string toldUnmade;
    /// Taken by a recompute run here: the hook for as long as it runs
    std::unique_ptr<Supplier> borrowed;
    /// Objects whose execute() crashed a worker on what they read now, each
    /// with the error it is left in: not executed here (sec 34)
    std::map<std::string, std::string> crashed;
    /// Objects that crashed a worker once: a recompute reaching one is
    /// handed to a worker whatever it is expected to take
    std::set<std::string> risky;
    /// Of those, how many recomputes since its last crash a worker made it
    /// in and were put in: at Workers/RiskyClearAfter it is risky no more
    /// (docs/WorkerProcess.md sec 56)
    std::map<std::string, int> clean;
    /// What was kept of an object deleted, by its id: an undo brings the
    /// same object back, and it reads what it read (sec 121)
    struct Gone
    {
        std::string name;
        std::string why;
        bool refused = false;
        bool risky = false;
        int clean = 0;
    };
    std::map<long, Gone> gone;
    /// Objects not executed in the recompute here that is under way, each
    /// with the error it is left in: the risky ones of a set whose worker
    /// died at no object that is known (handOverRisky). Not kept: the next
    /// recompute is a worker's to try again
    std::map<std::string, std::string> held;
    /// The last job ended with its worker dead, and no object was refused
    /// for it
    bool diedUnsaid = false;
    WorkerRecompute::Info info;
    std::vector<fastsignals::scoped_connection> conns;
    /// Each worker's part of the recompute: one, or more where it is split
    /// (secs 42, 44). Its job; its result, come and not put in yet; the job
    /// that result is of; and the numbers its objects gave things there,
    /// [name, kind, from, to] (sec 36). All put in at once, when all are
    /// over
    struct Part
    {
        WorkerPool::JobId job = 0;
        std::string file;
        WorkerPool::JobId fileJob = 0;
        json numbers;
        /// What its objects did to their views there (sec 73)
        json views;
        /// What it was asked for beside the job, and did not make (sec 125)
        json due;
        /// Its result's times (WorkerPool::Result::queued, ...)
        double queued = 0;
        double setup = 0;
        double handler = 0;
        double returned = 0;
        /// What it was handed, by name
        std::vector<std::string> names;
        /// Why its job was dropped -- an edit that reached it -- or nothing
        std::string dropped;
    };
    std::vector<Part> parts;
    /// When the one with the workers was started, how long start() took,
    /// and when its last part's result was read here (sec 53)
    double startedAt = 0;
    double startSeconds = 0;
    double resultAt = 0;
};

/// A job with the workers, of any part
bool making(const State& s)
{
    for (auto& p : s.parts) {
        if (p.job) {
            return true;
        }
    }
    return false;
}

/// A result come and not put in yet, of any part
bool hasResult(const State& s)
{
    for (auto& p : s.parts) {
        if (!p.file.empty()) {
            return true;
        }
    }
    return false;
}

/// No job with the workers any more, of any part
void dropJobs(State& s)
{
    for (auto& p : s.parts) {
        p.job = 0;
    }
}

std::map<const Document*, std::unique_ptr<State>>& states()
{
    static std::map<const Document*, std::unique_ptr<State>> map;
    return map;
}

State* stateOf(const Document& doc)
{
    auto it = states().find(&doc);
    return it == states().end() ? nullptr : it->second.get();
}

State* stateByName(const std::string& name)
{
    auto doc = GetApplication().getDocument(name.c_str());
    return doc ? stateOf(*doc) : nullptr;
}

void changed(State& s)
{
    s.info.running = making(s) || hasResult(s) || s.again;
    s.info.crashed.clear();
    for (auto& [name, why] : s.crashed) {
        s.info.crashed.push_back(name);
    }
    s.info.risky.assign(s.risky.begin(), s.risky.end());
    WorkerRecompute::signalChanged(s.doc);
}

/// The workers whose results came are told these were not put in, or not
/// all of them: each holds a copy that is where its result would have
/// brought the document, and what its next recompute makes the same there
/// would not be sent again (docs/WorkerProcess.md sec 75)
void spoil(State& s)
{
    auto pool = WorkerPool::of(s.doc, false);
    for (auto& p : s.parts) {
        if (p.fileJob) {
            if (pool) {
                pool->spoiled(p.fileJob);
            }
            p.fileJob = 0;
        }
    }
}

void dropFile(State& s)
{
    bool any = false;
    for (auto& p : s.parts) {
        if (!p.file.empty()) {
            Base::FileInfo(p.file).deleteFile();
            p.file.clear();
            any = true;
        }
    }
    if (any) {
        spoil(s);
    }
}

void schedule(State& s);

/// A drop that was no edit's, once nothing is with the workers or waiting:
/// handed over again the first time, failed the second -- before changed(),
/// so that a client watching sees it still running, or failed
void settleDrop(State& s)
{
    if (!s.redo || s.applying || making(s) || hasResult(s)) {
        return;
    }
    s.redo = false;
    if (!s.retried) {
        s.retried = true;
        s.again = true;
        s.info.reason = std::string(WorkerPool::NotAnEdit) + ": handed over again";
        FC_LOG(s.doc.getName() << ": a worker's recompute dropped by no edit, handed over again");
        schedule(s);
        return;
    }
    s.retried = false;
    ++s.info.failed;
    s.info.reason = std::string(WorkerPool::NotAnEdit) + ", twice";
    FC_LOG(s.doc.getName() << ": a worker's recompute dropped by no edit twice: not handed over");
}

/** The numbers a worker's objects gave things, taken as this process's:
 * false, `why` said, when one of those objects gave numbers here since the
 * worker was told what it had given -- the two may be the same numbers for
 * different things (docs/WorkerProcess.md sec 36).
 */
bool takeNumbers(Document& doc, const json& numbers, std::string& why)
{
    if (!numbers.is_array()) {
        return true;
    }
    std::vector<std::tuple<DocumentObject*, int, long>> take;
    for (auto& n : numbers) {
        if (!n.is_array() || n.size() != 4) {
            why = "its numbers do not read";
            return false;
        }
        auto obj = doc.getObject(n[0].get<std::string>().c_str());
        if (!obj) {
            why = n[0].get<std::string>() + " is gone";
            return false;
        }
        const int kind = n[1].get<int>();
        long here = 0;
        for (auto& [k, last] : doc.givenNumbers(*obj)) {
            if (k == kind) {
                here = last;
            }
        }
        if (here > n[2].get<long>()) {
            why = std::string(obj->getFullName()) + " gave numbers here since";
            return false;
        }
        take.emplace_back(obj, kind, n[3].get<long>());
    }
    for (auto& [obj, kind, last] : take) {
        doc.noteGivenNumber(*obj, kind, last);
    }
    return true;
}

/// Fill a supplier from the result that came; false, the reason noted and
/// the result dropped, when it does not read
bool supplierFor(State& s, std::unique_ptr<Supplier>& supplier)
{
    supplier = std::make_unique<Supplier>(s.doc);
    supplier->joined = s.joined;
    std::string why;
    // Each part's result, taken out: the base is the first part's, or the
    // first that made one; the others are then added (docs/WorkerProcess.md
    // secs 42, 44)
    std::vector<std::pair<std::string, json>> results;
    for (auto& p : s.parts) {
        results.emplace_back(std::move(p.file), std::move(p.numbers));
        p.file.clear();
        p.numbers = json();
    }
    std::size_t base = 0;
    while (base < results.size() && results[base].first.empty()) {
        ++base;
    }
    auto dropRest = [&](std::size_t from) {
        for (std::size_t k = from; k < results.size(); ++k) {
            if (!results[k].first.empty()) {
                Base::FileInfo(results[k].first).deleteFile();
            }
        }
    };
    bool ok = base < results.size();
    if (!ok) {
        why = "no part made a result";
    }
    else {
        ok = supplier->read(results[base].first, s.tables, why)
            && takeNumbers(s.doc, results[base].second, why) && supplier->takeStrings(why);
        Base::FileInfo(results[base].first).deleteFile();
    }
    if (!ok) {
        dropRest(base + 1);
        supplier.reset();
        spoil(s);
        s.info.reason = "a worker's recompute not put in: " + why;
        ++s.info.failed;
        FC_WARN(s.doc.getName() << ": " << s.info.reason);
        return false;
    }
    if (base) {
        for (auto& [name, list] : supplier->entries) {
            supplier->part[name] = base;
        }
    }
    for (std::size_t k = base + 1; k < results.size(); ++k) {
        const std::string& other = results[k].first;
        if (other.empty()) {
            continue;
        }
        // What this part made that those before it did not: its numbers for
        // those only -- what both made counted the same numbers from the same
        // start -- and its strings under their ids. Not taken, its objects
        // are executed here, as any the worker did not make
        Supplier half(s.doc);
        std::string why2;
        bool taken = half.read(other, s.tables, why2);
        std::set<std::string> adds;
        if (taken) {
            adds = supplier->addsOf(half);
            json mine = json::array();
            if (results[k].second.is_array()) {
                for (auto& n : results[k].second) {
                    if (n.is_array() && !n.empty() && n[0].is_string()
                        && adds.count(n[0].get<std::string>())) {
                        mine.push_back(n);
                    }
                }
            }
            // Its strings by id only: one string table read by content is
            // the base's (Supplier::takeStrings)
            auto hasher = s.doc.getStringHasher();
            if (!half.byId || !hasher) {
                why2 = "it sent no strings by id";
                taken = false;
            }
            else {
                taken = takeNumbers(s.doc, mine, why2) && hasher->takeRows(half.rows, &why2);
            }
        }
        Base::FileInfo(other).deleteFile();
        if (taken) {
            supplier->merge(half, adds, k);
        }
        else {
            FC_WARN(s.doc.getName() << ": part " << k + 1 << " of a split recompute not put in: "
                                    << why2);
        }
    }
    return true;
}

void noteSupplied(State& s, const Supplier& supplier)
{
    s.info.suppliedSecond = 0;
    for (auto& name : supplier.fromWorker) {
        s.info.suppliedSecond += supplier.partOf(name) ? 1 : 0;
    }
    s.info.objects = static_cast<long>(s.names.size());
    s.info.supplied = supplier.supplied;
    s.info.executedHere = supplier.executedHere;
    s.info.madeHere = supplier.madeByType;
    s.info.joinedHere = supplier.joinedHere;
    s.info.executedHereNames = supplier.hereNames;
    s.info.unused = supplier.unused();
    s.info.inner = supplier.innerMade;
    s.info.byId = supplier.takenById;
    s.info.byContentWhy = supplier.byContentWhy;
    s.info.workerSeconds = supplier.seconds;
    s.info.bytes = supplier.bytes;
}

bool safeNow(const Document& doc)
{
    return !doc.testStatus(Document::Recomputing) && !doc.isPerformingTransaction()
        && !doc.testStatus(Document::Restoring);
}

void schedule(State& s);

/// Put in the result that came, as a recompute of what it recomputed
void apply(State& s)
{
    // Every part of a split one over first (secs 42, 44)
    if (!hasResult(s) || s.applying || making(s)) {
        return;
    }
    if (!safeNow(s.doc)) {
        schedule(s);
        return;
    }
    // The put-in is the program filling the document in, as a load is, not
    // a user's edit. Its timer can fire in a command's nested event loop,
    // with that command's edit guard standing, and a document still loading
    // (LiveImport) would then refuse the put-in partway (register 308).
    Document::UserEditSuspend program;
    const double reading = now();
    // The times of the part that came last, the one waited for
    const State::Part* last = nullptr;
    for (auto& p : s.parts) {
        if (!p.file.empty() && (!last || p.queued + p.returned > last->queued + last->returned)) {
            last = &p;
        }
    }
    // Side by side, as it was split for (sec 79): parts that came in and
    // ran one after another -- the worker counted on did not come up in
    // time, and the first part's took the next -- are not a split
    if (s.parts.size() > 1) {
        std::vector<std::pair<double, double>> ran;
        for (auto& p : s.parts) {
            if (!p.file.empty()) {
                ran.emplace_back(p.queued, p.queued + p.returned);
            }
        }
        std::sort(ran.begin(), ran.end());
        bool together = ran.size() < 2;  // a part dropped or failed: not known
        double end = ran.empty() ? 0 : ran[0].second;
        for (std::size_t k = 1; k < ran.size() && !together; ++k) {
            together = ran[k].first < end;
            end = std::max(end, ran[k].second);
        }
        if (!together && s.info.split > 0) {
            --s.info.split;
            FC_LOG(s.doc.getName() << ": a recompute split over " << s.parts.size()
                                   << " workers ran one part after another: not counted");
        }
    }
    WorkerRecompute::Info::Times times;
    times.start = s.startSeconds;
    if (last) {
        times.queued = last->queued;
        times.setup = last->setup;
        times.job = last->handler;
        times.returned = last->returned;
    }
    times.held = s.resultAt > 0 ? reading - s.resultAt : 0;
    std::unique_ptr<Supplier> supplier;
    if (!supplierFor(s, supplier)) {
        changed(s);
        return;
    }
    times.read = now() - reading;
    // Of a split one, what only a part that was dropped was handed, and the
    // joins over the parts, are left out, to the next recompute, as an edit
    // leaves what it drops. Put in, they would be executed here, with no
    // worker's values for them (docs/WorkerProcess.md sec 77)
    std::set<std::string> left;
    std::string dropped;
    if (s.parts.size() > 1) {
        std::set<std::string> kept;
        for (auto& p : s.parts) {
            if (p.dropped.empty()) {
                kept.insert(p.names.begin(), p.names.end());
            }
            else if (dropped.empty()) {
                dropped = p.dropped;
            }
        }
        for (auto& p : s.parts) {
            if (!p.dropped.empty()) {
                for (auto& name : p.names) {
                    if (!kept.count(name)) {
                        left.insert(name);
                    }
                }
            }
        }
        if (!dropped.empty()) {
            left.insert(s.joined.begin(), s.joined.end());
        }
    }
    // What is touched already, or is to be: the rest is the put-in's
    std::set<long> touched;
    for (auto obj : s.doc.getObjects()) {
        if (obj->isTouched()) {
            touched.insert(obj->getID());
        }
    }
    std::vector<DocumentObject*> objs;
    for (auto& name : s.names) {
        if (auto obj = s.doc.getObject(name.c_str())) {
            touched.insert(obj->getID());
        }
        if (left.count(name)) {
            continue;
        }
        if (auto obj = s.doc.getObject(name.c_str())) {
            objs.push_back(obj);
        }
    }
    const double began = now();
    TransactionLog* log = s.doc.getTransactionLog();
    const int64_t before = log ? log->lastSeq() : 0;
    // A put-in that threw stopped part way: what it had not come to is left
    // touched, and the workers' copies are where the whole result would have
    // brought the document (docs/WorkerProcess.md sec 77)
    bool aborted = false;
    std::string threw;
    {
        Base::FlagToggler<bool> applying(s.applying, false);
        try {
            s.doc.recompute(objs, s.forced);
            supplier->removeAfter();
        }
        catch (Base::AbortException& e) {
            aborted = true;
            threw = e.what();
        }
        catch (Base::Exception& e) {
            e.ReportException();
            threw = e.what();
        }
        catch (std::exception& e) {
            FC_ERR(s.doc.getName() << ": putting a worker's recompute in: " << e.what());
            threw = e.what();
        }
    }
    // What their execute()s asked for there, asked for here
    for (auto& p : s.parts) {
        for (auto& n : p.due) {
            auto obj = n.is_string() ? s.doc.getObject(n.get<std::string>().c_str()) : nullptr;
            if (obj && !aborted && threw.empty() && !touched.count(obj->getID())) {
                obj->enforceRecompute();
            }
        }
        p.due = json::array();
    }
    // What the objects the worker made did to their views there, done to
    // their view providers here as their execute() would have, in the order
    // it was done: a view property set, a view provider's method called
    // (freecad.worker_gui.replay, docs/WorkerProcess.md sec 73)
    {
        json views = json::array();
        for (auto& p : s.parts) {
            for (auto& v : p.views) {
                if (v.is_object()
                    && supplier->fromWorker.count(v.value("object", std::string()))) {
                    views.push_back(v);
                }
            }
            p.views = json::array();
        }
        if (!views.empty()) {
            Base::PyGILStateLocker lock;
            try {
                Py::Module gui(PyImport_ImportModule("freecad.worker_gui"), true);
                Py::Callable replay(gui.getAttr("replay"));
                Py::Tuple args(2);
                args.setItem(0, Py::String(s.doc.getName()));
                args.setItem(1, Py::String(views.dump()));
                replay.apply(args);
            }
            catch (Py::Exception&) {
                Base::PyException e;
                e.ReportException();
            }
        }
    }
    s.info.applySeconds = now() - began;
    times.apply = s.info.applySeconds;
    times.total = s.startedAt > 0 ? now() - s.startedAt : 0;
    s.info.times = times;
    if (aborted || !threw.empty()) {
        // Not counted as put in, and nothing in it trusted as made cleanly.
        // A user's abort is a drop: what is touched stays touched, as after
        // an edit. Anything else is a failure, which the client recomputes
        // here
        spoil(s);
        noteSupplied(s, *supplier);
        s.info.leftOut = static_cast<long>(left.size());
        if (aborted) {
            ++s.info.cancelled;
            s.info.reason = "putting it in was stopped";
        }
        else {
            ++s.info.failed;
            s.info.reason = "putting it in threw: " + threw;
        }
        FC_WARN(s.doc.getName() << ": a worker's recompute not all put in: " << s.info.reason);
        supplier.reset();
        changed(s);
        return;
    }
    // The rows it was put in as, and what in them is the worker's: told to
    // the worker that made it, which keeps those values as it holds them
    // when it next moves across the rows (docs/WorkerProcess.md sec 29)
    if (log && log->lastSeq() > before && !supplier->fromWorker.empty()) {
        if (auto pool = WorkerPool::of(s.doc, false)) {
            // Each part's worker told what is its own
            std::vector<std::vector<std::string>> own(s.parts.size());
            for (auto& name : supplier->fromWorker) {
                const std::size_t k = supplier->partOf(name);
                if (k < own.size()) {
                    own[k].push_back(name);
                }
            }
            for (std::size_t k = 0; k < own.size(); ++k) {
                if (!own[k].empty() && s.parts[k].fileJob) {
                    pool->putIn(s.parts[k].fileJob, before + 1, log->lastSeq(), own[k]);
                }
            }
        }
    }
    for (auto& p : s.parts) {
        p.fileJob = 0;
    }
    noteSupplied(s, *supplier);
    // What crashed a worker once, made by one and put in again without a
    // crash: after a few of those it is trusted as any other object, and its
    // recomputes are not handed to a worker for it any more. A crash again
    // starts the count over (quarantine)
    if (!s.risky.empty()) {
        const long after = App::WorkerParams::getRiskyClearAfter();
        for (auto& name : supplier->fromWorker) {
            if (!s.risky.count(name) || s.crashed.count(name)) {
                continue;
            }
            if (after > 0 && ++s.clean[name] >= after) {
                s.risky.erase(name);
                s.clean.erase(name);
                FC_LOG(s.doc.getName() << "." << name << ": made by a worker " << after
                                       << " times since its crash, no longer handed to one");
            }
        }
    }
    ++s.info.applied;
    s.info.leftOut = static_cast<long>(left.size());
    s.info.reason = left.empty() ? std::string() : "part of it was dropped: " + dropped;
    supplier.reset();
    if (!s.redo) {
        s.retried = false;
    }
    settleDrop(s);
    // Asked for by an execute() or by what observes a recompute, and in no
    // dependency of what was made: the drawing of an exploded view, whose assembly moved its
    // parts. A recompute here goes over the whole document and executes it
    // in the same one or in its second pass; the job was of what was found
    // due before it, and the put-in left it touched (docs/WorkerProcess.md
    // sec 125)
    if (s.whole && !s.followed && !s.again && !s.redo && left.empty()) {
        const auto& all = s.doc.getObjects();
        if (std::any_of(all.begin(), all.end(), [&](DocumentObject* obj) {
                return obj->isTouched() && !touched.count(obj->getID());
            })) {
            s.followed = true;
            s.again = true;
            FC_LOG(s.doc.getName() << ": what a worker's recompute left due, handed over after it");
            schedule(s);
        }
    }
    changed(s);
}

/// What a recompute of part of the document left of the one handed over,
/// handed over again
void startAgain(State& s)
{
    if (!s.again) {
        return;
    }
    if (!safeNow(s.doc)) {
        schedule(s);
        return;
    }
    s.again = false;
    std::string why;
    s.startingAgain = true;
    const bool started = WorkerRecompute::start(s.doc, {}, &why, s.forced);
    s.startingAgain = false;
    if (!started) {
        if (why != "nothing to recompute") {
            // Its client recomputes here, as for one a worker could not make
            ++s.info.failed;
            s.info.reason = why;
        }
        changed(s);
    }
}

void schedule(State& s)
{
    if (s.timer) {
        return;
    }
    s.timer = true;
    const std::string name = s.doc.getName();
    QTimer::singleShot(0, [name]() {
        if (auto s = stateByName(name)) {
            s->timer = false;
            if (s->again) {
                startAgain(*s);
            }
            else {
                apply(*s);
            }
        }
    });
}

/** A job whose workers died over it, each in the same object's execute():
 * that object is not executed here on what it reads now, which would take
 * this process with it (docs/WorkerProcess.md sec 34). It is left in an error
 * that says so; what depends on it stays touched. A death with nothing said,
 * or in different objects, is put down to nothing: a worker may be ended
 * for want of memory.
 */
void quarantine(State& s, const WorkerPool::Result& r)
{
    if (!r.died || r.diedAt.empty() || r.diedAt.back().empty()) {
        return;
    }
    const std::string& name = r.diedAt.back();
    for (auto& where : r.diedAt) {
        if (where != name) {
            return;
        }
    }
    DocumentObject* obj = s.doc.getObject(name.c_str());
    if (!obj) {
        return;
    }
    std::string why = "its recompute crashed a worker process";
    if (r.diedAt.size() == 2) {
        why += " twice";
    }
    else if (r.diedAt.size() > 2) {
        why += " " + std::to_string(r.diedAt.size()) + " times";
    }
    std::string how = r.how;
    if (how.rfind("crashed (", 0) == 0) {
        how = how.substr(9, how.size() - 10);
    }
    if (!how.empty()) {
        why += " (" + how + ")";
    }
    why += ". It is not recomputed in this process, which it would crash too: change it, or what "
           "it uses, to have it tried again";
    if (!r.crashLog.empty()) {
        why += ". What was on the worker's stack is in " + r.crashLog;
    }
    s.crashed[name] = why;
    s.risky.insert(name);
    s.clean.erase(name);
    s.doc.setErrorDescription(obj, why.c_str());
    FC_ERR(obj->getFullName() << ": " << why);
}

/** A recompute handed over for what crashed a worker before that did not
 * end in `bound` seconds (handOverRisky()): its job is cancelled, and the
 * object its worker was executing then -- or, not said, what it reaches
 * that crashed one -- is left as a death leaves it: in an error that says
 * so, not executed here, where it would hold the application as long.
 * Said once for each object in a session.
 */
void tookTooLong(State& s, double bound)
{
    std::set<std::string> at;
    if (auto pool = WorkerPool::of(s.doc, false)) {
        for (auto& p : pool->progress()) {
            if (p.tag == s.tag && p.stage == WorkerPool::Progress::Stage::Making
                && !p.at.empty()) {
                at.insert(p.at);
            }
        }
    }
    if (at.empty()) {
        for (auto& name : s.names) {
            if (s.risky.count(name)) {
                at.insert(name);
            }
        }
    }
    WorkerRecompute::cancel(s.doc, "it took longer than expected in a worker");
    static std::set<std::string> told;
    for (auto& name : at) {
        DocumentObject* obj = s.doc.getObject(name.c_str());
        if (!obj) {
            continue;
        }
        std::ostringstream ss;
        ss << "its recompute, handed to a worker because it crashed one before, took longer than "
              "expected there: not done after "
           << static_cast<long>(bound)
           << " s, and ended. It is not recomputed in this process, which it would hold as "
              "long: change it, or what it uses, to have it tried again";
        const std::string why = ss.str();
        s.crashed[name] = why;
        s.risky.insert(name);
        s.clean.erase(name);
        s.doc.setErrorDescription(obj, why.c_str());
        if (told.insert(std::string(s.doc.getName()) + "#" + name).second) {
            FC_WARN(obj->getFullName() << ": " << why);
        }
    }
}

/// Whether `obj` is not to be executed here (RecomputeHook::setRefusal)
bool refuseCrashed(const DocumentObject& obj, std::string& why)
{
    auto doc = obj.getDocument();
    State* s = doc ? stateOf(*doc) : nullptr;
    if (!s || (s->crashed.empty() && s->held.empty()) || !obj.getNameInDocument()) {
        return false;
    }
    auto it = s->crashed.find(obj.getNameInDocument());
    if (it == s->crashed.end()) {
        it = s->held.find(obj.getNameInDocument());
        if (it == s->held.end()) {
            return false;
        }
    }
    why = it->second;
    return true;
}

void done(const std::string& name, WorkerPool::JobId id, WorkerPool::Result& r)
{
    State* s = stateByName(name);
    if (!s || !id) {
        return;
    }
    // Which part (secs 42, 44): each result is kept apart, and all are put
    // in together when all are over
    State::Part* part = nullptr;
    for (auto& p : s->parts) {
        if (p.job == id) {
            part = &p;
        }
    }
    if (!part) {
        return;
    }
    part->job = 0;
    switch (r.status) {
        case WorkerPool::Result::Status::Done:
            // An object it failed to recompute is said to have failed here
            // as the result is put in: the worker's saying so is not said
            // again (docs/WorkerProcess.md sec 27)
            r.messages.erase(std::remove_if(r.messages.begin(), r.messages.end(),
                                            [](const WorkerPool::Message& m) {
                                                return m.level == Base::LogStyle::Error
                                                    && m.text.find("Failed to recompute ")
                                                    != std::string::npos;
                                            }),
                             r.messages.end());
            if (r.file.empty()) {
                ++s->info.failed;
                s->info.reason = "the worker wrote nothing";
                break;
            }
            {
                json output = json::parse(r.output, nullptr, false);
                json numbers = output.is_object() ? output.value("numbers", json::array())
                                                  : json::array();
                // What the worker left to be made here for what it has not
                // got (sec 72): said once a session for each class of a
                // document, where the user reads it
                if (output.is_object()) {
                    static std::set<std::string> told;
                    for (auto& n : output.value("wouldRun", json::array())) {
                        if (n.is_string()) {
                            s->info.wouldRunThere.push_back(n.get<std::string>());
                        }
                    }
                    for (auto& f : output.value("faked", json::array())) {
                        if (!f.is_object()) {
                            continue;
                        }
                        WorkerRecompute::Info::Faked one;
                        one.object = f.value("object", std::string());
                        one.label = f.value("label", std::string());
                        one.cls = f.value("class", std::string());
                        one.builtin = f.value("builtin", true);
                        for (auto& u : f.value("used", json::array())) {
                            if (u.is_string()) {
                                one.used += (one.used.empty() ? "" : ", ") + u.get<std::string>();
                            }
                        }
                        s->info.faked.push_back(one);
                        if (!told.insert(name + "#" + (one.cls.empty() ? one.object : one.cls))
                                 .second) {
                            continue;
                        }
                        // The install's own code is a worker's to make: one
                        // made here is a fault to fix (sec 73), not an addon's
                        Base::Console().warning(
                            "%s#%s (%s)%s is recomputed in this process, not by a worker: its "
                            "execute() uses %s, which a worker process has not got%s\n",
                            name.c_str(), one.object.c_str(), one.label.c_str(),
                            one.cls.empty() ? "" : (", of " + one.cls).c_str(), one.used.c_str(),
                            one.builtin ? " (built-in code: a fault, please report it)" : "");
                    }
                }
                part->file = r.file;
                part->fileJob = id;
                part->numbers = std::move(numbers);
                part->views =
                    output.is_object() ? output.value("views", json::array()) : json::array();
                part->due =
                    output.is_object() ? output.value("due", json::array()) : json::array();
                part->queued = r.queued;
                part->setup = r.setup;
                part->handler = r.seconds;
                part->returned = r.returned;
                s->resultAt = now();
            }
            r.file.clear();  // ours now, in the pool's directory until put in
            break;
        case WorkerPool::Result::Status::Failed:
            ++s->info.failed;
            s->info.reason = r.error;
            FC_LOG(name << ": a worker did not recompute: " << r.error);
            {
                const std::size_t refused = s->crashed.size();
                quarantine(*s, r);
                s->diedUnsaid = r.died && s->crashed.size() == refused;
            }
            break;
        case WorkerPool::Result::Status::Unfit:
            ++s->info.unfit;
            s->info.reason = r.error;
            if (r.error.rfind(FakedPrefix, 0) == 0) {
                // Taken back whole for a fake (sec 72): whose code it was
                WorkerRecompute::Info::Faked one;
                one.used = r.error.substr(std::strlen(FakedPrefix));
                const std::string tail(BuiltInSuffix);
                one.builtin = r.error.size() >= tail.size()
                    && r.error.compare(r.error.size() - tail.size(), tail.size(), tail) == 0;
                s->info.faked.push_back(one);
            }
            FC_LOG(name << ": a worker cannot recompute: " << r.error);
            break;
        case WorkerPool::Result::Status::Cancelled:
            ++s->info.cancelled;
            s->info.reason = r.error;
            part->dropped = r.error.empty() ? std::string("dropped") : r.error;
            if (r.error == WorkerPool::NotAnEdit) {
                s->redo = true;
            }
            break;
    }
    if (!making(*s) && hasResult(*s)) {
        schedule(*s);
    }
    settleDrop(*s);
    changed(*s);
}

std::set<DocumentObject*> reachOf(const Document& doc, const std::vector<DocumentObject*>& objs);

/// What the recompute of `objs` reaches that is to be tried again after a
/// crash and is not refused: not executed in the recompute here that is
/// under way, and left in the error `why` (State::held)
void holdUntried(State& s, const Document& doc, const std::vector<DocumentObject*>& objs,
                 const char* why)
{
    for (auto obj : reachOf(doc, objs)) {
        const char* name = obj->getNameInDocument();
        if (name && s.risky.count(name) && !s.crashed.count(name)) {
            s.held[name] = why;
        }
    }
}

/** A recompute asked here that reaches an object which crashed a worker
 * before: made by a worker first, waited for (docs/WorkerProcess.md sec 37).
 * The GUI hands such a recompute to a worker itself; this is for the rest --
 * a script's doc.recompute(), the console -- and for the GUI's own calls
 * that recompute at once.
 */
bool handOverRisky(Document& doc, const std::vector<DocumentObject*>& objs)
{
    // A try whose worker dies in an object leaves that object refused
    // (quarantine). The recompute may reach another that no worker has
    // tried yet -- two that crashed, both to be tried again by one change
    // of what they read; a copy beside its original -- and the recompute
    // here, which this returns to, would execute that one: it is tried in
    // its turn, for as long as a try refused one more (register 1089).
    // Each such try leaves one fewer to try
    bool handed = false;
    for (;;) {
        State* s = stateOf(doc);
        if (s && !s->applying) {
            s->held.clear();
        }
        if (!s || s->risky.empty() || s->applying || making(*s) || hasResult(*s)) {
            return handed;
        }
        if (!App::WorkerParams::getHandOverRisky()) {
            return handed;
        }
        // One tried again since its crash: one still refused is not
        // executed, here or there, and needs no worker
        bool reaches = false;
        for (auto obj : reachOf(doc, objs)) {
            const char* name = obj->getNameInDocument();
            if (name && s->risky.count(name) && !s->crashed.count(name)) {
                reaches = true;
                break;
            }
        }
        if (!reaches) {
            return handed;
        }
        const std::size_t refused = s->crashed.size();
        std::string why;
        // Reached from a recompute that is being made: of a document that
        // skips recomputes, a forced one. Not tried again on a second
        // worker when its worker dies: it crashed one before, and this is
        // the GUI's thread waiting (WorkerPool::Job::once)
        s->handingOver = true;
        const bool started =
            WorkerRecompute::start(doc, objs, &why, doc.testStatus(Document::SkipRecompute));
        s->handingOver = false;
        if (!started) {
            FC_LOG(doc.getName()
                   << ": a recompute reaching what crashed a worker made here: " << why);
            return handed;
        }
        FC_LOG(doc.getName() << ": a recompute reaching what crashed a worker, made by one");
        if (!handed) {
            ++s->info.handedOver;
        }
        const long failed = s->info.failed;
        const long applied = s->info.applied;
        // Put in as it comes (wait() applies it), or the worker died again:
        // what crashed is then refused here (quarantine). Waited for so
        // long only: a worker's time to be ready, and the job's -- four
        // times what it reaches took when last made, at least a minute. A
        // job that hangs would otherwise hold this thread for ever
        const double bound = WorkerPool::readySeconds()
            + std::max(60.0, 4 * WorkerRecompute::expectedSeconds(doc, objs));
        WorkerRecompute::wait(doc, bound);
        s = stateOf(doc);
        if (s && making(*s)) {
            tookTooLong(*s, bound);
            // What else it reaches that was to be tried again never came
            // back, made there or not: it is not known to have crashed
            // again, and is not executed here for that either, as after a
            // death at no object
            holdUntried(*s, doc, objs,
                        "its recompute was handed to a worker with others, and the time for it "
                        "was up before it came back. It crashed a worker before, and is not "
                        "recomputed in this process for that: recompute again to have it tried "
                        "by a worker");
            return true;
        }
        if (!s) {
            return handed;
        }
        if (s->info.applied > applied) {
            return true;
        }
        if (!(s->info.failed > failed)) {
            return handed;
        }
        handed = true;
        // A death put down to no object, or a job the worker could not
        // make: nothing more is refused, and nothing more is learnt by
        // another try
        if (s->crashed.size() <= refused) {
            // A worker died making a set that holds objects known to have
            // crashed one, and at which is not known: the one moment this
            // process should not make that set itself. The risky ones it
            // reaches are not executed here this time; they stay to be
            // recomputed, in an error that says why, and the next
            // recompute is a worker's to try. The rest is made here
            if (s->diedUnsaid) {
                holdUntried(*s, doc, objs,
                            "a worker process died while recomputing it with others, and at "
                            "which of them is not known. It crashed a worker before, and is "
                            "not recomputed in this process for that: recompute again to "
                            "have it tried by a worker");
            }
            return true;
        }
    }
}

State& stateFor(Document& doc)
{
    auto& slot = states()[&doc];
    if (slot) {
        return *slot;
    }
    slot = std::make_unique<State>(doc);
    State& s = *slot;
    RecomputeHook::setRefusal(&refuseCrashed);
    RecomputeHook::setHandover(&handOverRisky);
    static fastsignals::scoped_connection gone =
        GetApplication().signalDeleteDocument.connect([](const Document& d) {
            states().erase(&d);
        });
    // A recompute run here meanwhile: the result that came is put in by it;
    // one being made is waited for; one queued is taken back and done here
    s.conns.emplace_back(doc.signalBeforeRecompute.connect([&s](const Document&) {
        if (s.applying) {
            return;
        }
        s.borrowed.reset();
        for (auto& p : s.parts) {
            WorkerPool::JobId* job = &p.job;
            if (!*job) {
                continue;
            }
            if (auto pool = WorkerPool::of(s.doc, false)) {
                const WorkerPool::JobId id = *job;
                WorkerPool::Result death;
                if (pool->claim(id, &death) != WorkerPool::Claim::Done && *job == id) {
                    *job = 0;
                    ++s.info.cancelled;
                    s.info.reason = "recomputed here";
                    // Its worker died in an object's execute() as this
                    // waited: the recompute about to run here would execute
                    // that object next, and go the same way (sec 34). Once
                    // is enough here, where there is no second worker to
                    // try it on first
                    quarantine(s, death);
                }
            }
            else {
                *job = 0;
            }
        }
        if (hasResult(s) && supplierFor(s, s.borrowed)) {
            ++s.info.borrowed;
        }
        changed(s);
    }));
    s.conns.emplace_back(doc.signalRecomputed.connect(
        [&s](const Document&, const std::vector<DocumentObject*>& made) {
            if (!s.applying) {
                s.held.clear();
            }
            if (s.borrowed && !s.applying) {
                noteSupplied(s, *s.borrowed);
                s.borrowed.reset();
                // A recompute of part of the document: what the result was
                // made for and it did not reach is touched still, and the
                // result is spent. Handed over again
                const std::set<DocumentObject*> reached(made.begin(), made.end());
                for (auto& name : s.names) {
                    auto obj = s.doc.getObject(name.c_str());
                    if (obj && !reached.count(obj) && obj->mustRecompute()) {
                        spoil(s);
                        s.again = true;
                        s.info.reason = "a recompute here took part of it";
                        schedule(s);
                        changed(s);
                        break;
                    }
                }
            }
        }));
    // A change of what the result is made of, between its coming and its
    // being put in: dropped, as the pool drops a job it reaches
    auto reaches = [&s](const std::set<DocumentObject*>& objs) {
        for (auto obj : objs) {
            if (obj && obj->getNameInDocument()
                && std::find(s.names.begin(), s.names.end(), obj->getNameInDocument())
                    != s.names.end()) {
                return true;
            }
        }
        return false;
    };
    // What a crashed object reads, or it, changed by hand (an edit, an undo):
    // it is tried again, in a worker first (sec 34)
    s.conns.emplace_back(doc.signalChangedObject.connect(
        [&s](const DocumentObject& obj, const Property& prop) {
            if (s.crashed.empty() || s.applying || s.doc.testStatus(Document::Recomputing)
                || obj.isRecomputing()
                || (WriteScope::causes() & (WriteCause::Animation | WriteCause::Recompute))) {
                return;
            }
            // Not the document's own bookkeeping, which is in the file and
            // in no step (no WriteEffect::Undo): a copy writes the id its
            // original is known by onto the original, and that lifted the
            // refusal of an object nobody had changed (register 1089). A link
            // whose file is closed or found is in none either, and is read
            const unsigned fx = s.doc.writeEffects(prop);
            if (!(fx & WriteEffect::Dirty)
                || !((fx & WriteEffect::Undo) || (WriteScope::causes() & WriteCause::LinkedFile))) {
                return;
            }
            const std::set<DocumentObject*> reached = writeReaches(obj, prop);
            bool lifted = false;
            for (auto it = s.crashed.begin(); it != s.crashed.end();) {
                auto crashed = s.doc.getObject(it->first.c_str());
                if (crashed && reached.count(crashed)) {
                    FC_LOG(crashed->getFullName() << ": " << obj.getFullName() << "."
                                                  << prop.getName()
                                                  << " changed, to be tried again");
                    it = s.crashed.erase(it);
                    // Its error was the crash's: what it says next is its
                    // recompute's. A task panel's OK refuses an object left
                    // in error
                    crashed->purgeError();
                    lifted = true;
                }
                else {
                    ++it;
                }
            }
            if (lifted) {
                changed(s);
            }
        }));
    s.conns.emplace_back(doc.signalChangedObject.connect(
        [&s, reaches](const DocumentObject& obj, const Property& prop) {
            // One object's own recompute output, made outside a recompute
            // of the document, is no change of the design: as the pool
            // takes it (sec 92); nor are an older file's looks adopted as
            // its read ends (register 302)
            if (!hasResult(s) || s.applying || s.doc.testStatus(Document::Recomputing)
                || obj.isRecomputing()
                || (WriteScope::causes()
                    & (WriteCause::Animation | WriteCause::Recompute | WriteCause::Adoption))) {
                return;
            }
            const unsigned fx = s.doc.writeEffects(prop);
            if (!(fx & WriteEffect::Dirty)) {
                return;
            }
            if (reaches(writeReaches(obj, prop))) {
                const bool edit = s.doc.isPerformingTransaction()
                    || ((fx & WriteEffect::Step)
                        && !(WriteScope::causes()
                             & (WriteCause::ViewFit | WriteCause::Bookkeeping)));
                FC_LOG(s.doc.getName() << ": the result held dropped: "
                       << (obj.getNameInDocument() ? obj.getNameInDocument() : "?") << "."
                       << (prop.getName() ? prop.getName() : "?") << " written, "
                       << (edit ? "an edit" : "no edit") << " (effects " << fx << ", causes "
                       << WriteScope::causes() << ")");
                dropFile(s);
                ++s.info.cancelled;
                s.info.reason = edit ? WorkerPool::designChangedBy(&obj, &prop, "written")
                                     : std::string(WorkerPool::NotAnEdit);
                if (!edit) {
                    s.redo = true;
                    settleDrop(s);
                }
                changed(s);
            }
        }));
    s.conns.emplace_back(doc.signalDeletedObject.connect([&s](const DocumentObject& obj) {
        if (obj.getNameInDocument()) {
            // Kept aside under its id, for the undo that brings it back
            State::Gone gone;
            gone.name = obj.getNameInDocument();
            if (auto it = s.crashed.find(gone.name); it != s.crashed.end()) {
                gone.refused = true;
                gone.why = it->second;
            }
            gone.risky = s.risky.count(gone.name) != 0;
            if (auto it = s.clean.find(gone.name); it != s.clean.end()) {
                gone.clean = it->second;
            }
            if (gone.refused || gone.risky) {
                s.gone[obj.getID()] = std::move(gone);
            }
            s.risky.erase(obj.getNameInDocument());
            s.clean.erase(obj.getNameInDocument());
            if (s.crashed.erase(obj.getNameInDocument())) {
                changed(s);
            }
        }
    }));
    // Back by an undo, or gone again and back by a redo: the same object
    // under its id and its name, known as it was. The record went with the
    // delete, and the next recompute executed here what had crashed a
    // worker (register 1089)
    s.conns.emplace_back(doc.signalNewObject.connect([&s](const DocumentObject& obj) {
        auto it = s.gone.find(obj.getID());
        if (it == s.gone.end()) {
            return;
        }
        const State::Gone gone = std::move(it->second);
        s.gone.erase(it);
        const char* name = obj.getNameInDocument();
        if (!name || gone.name != name) {
            return;
        }
        if (gone.risky) {
            s.risky.insert(name);
        }
        if (gone.clean > 0) {
            s.clean[name] = gone.clean;
        }
        if (gone.refused) {
            s.crashed[name] = gone.why;
            auto back = s.doc.getObject(name);
            if (back) {
                back->setStatus(ObjectStatus::Error, true);
                s.doc.setErrorDescription(back, gone.why.c_str());
            }
        }
        changed(s);
    }));
    auto object = [&s](const char* what) {
        return [&s, what](const DocumentObject& obj) {
            if (hasResult(s) && !s.applying && !obj.isPreview()) {
                FC_LOG(s.doc.getName() << ": the result held dropped: "
                       << (obj.getNameInDocument() ? obj.getNameInDocument() : "?") << " "
                       << what << " (causes " << WriteScope::causes() << ")");
                dropFile(s);
                ++s.info.cancelled;
                s.info.reason = WorkerPool::designChangedBy(&obj, nullptr, what);
                changed(s);
            }
        };
    };
    s.conns.emplace_back(doc.signalNewObject.connect(object("added")));
    s.conns.emplace_back(doc.signalDeletedObject.connect(object("deleted")));
    return s;
}

}  // namespace

fastsignals::signal<void(const Document&)> WorkerRecompute::signalChanged;

namespace
{

/// What a recompute of `objs` -- none: of what is due, by the rule the
/// recompute here goes by (DocumentObject::isDueForRecompute) -- reaches:
/// them, and everything depending on them. An object only moved is due and
/// not made, here or there, but passed for what reads it (register 1075).
/// Not a tool's preview, which is in no copy of the document (1232)
std::set<DocumentObject*> reachOf(const Document& doc, const std::vector<DocumentObject*>& objs)
{
    std::set<DocumentObject*> seeds;
    if (objs.empty()) {
        for (auto obj : doc.getObjects()) {
            if (!obj->isPreview() && obj->isDueForRecompute()) {
                seeds.insert(obj);
            }
        }
    }
    else {
        for (auto obj : objs) {
            if (obj && obj->isAttachedToDocument() && obj->getDocument() == &doc
                && !obj->isPreview()) {
                seeds.insert(obj);
            }
        }
    }
    std::set<DocumentObject*> all;
    for (auto obj : seeds) {
        all.insert(obj);
        for (auto o : obj->getInListEx(true)) {
            if (o && o->isAttachedToDocument() && o->getDocument() == &doc && !o->isPreview()) {
                all.insert(o);
            }
        }
    }
    return all;
}

/** Two halves of the recompute of `all` for two workers, and the seconds
 * they are expected to save against one, by what each object took last
 * (expectedSeconds). The longest chain of `all` by those times is cut at
 * one of its objects: `first` is that object, the chain after it, all that
 * depends on them, and what they read in `all`; `second` the rest and what
 * it reads -- what both read, the chain before the cut among it, is in
 * both, made twice. The cut that saves most. 0, the halves empty, where
 * none leaves a second half (docs/WorkerProcess.md sec 42).
 */
double splitOf(const Document& doc, const std::set<DocumentObject*>& all,
               std::set<DocumentObject*>& first, std::set<DocumentObject*>& second)
{
    Times& slot = times()[&doc];
    if (!slot.read) {
        readRecorded(doc, slot);
    }
    std::map<DocumentObject*, double> cost;
    double total = 0;
    for (auto obj : all) {
        double c = 0;
        workerSeconds(slot, obj->getID(), c);
        cost[obj] = c;
        total += c;
    }
    // What each reads in `all`, and what reads it
    std::map<DocumentObject*, std::vector<DocumentObject*>> reads;
    std::map<DocumentObject*, std::vector<DocumentObject*>> users;
    for (auto obj : all) {
        for (auto dep : obj->getOutList()) {
            if (dep != obj && all.count(dep)) {
                reads[obj].push_back(dep);
                users[dep].push_back(obj);
            }
        }
    }
    // The longest chain ending at each object, by cost. A cycle would have
    // stopped the recompute; one is cut where it closes
    std::map<DocumentObject*, double> upto;
    std::map<DocumentObject*, DocumentObject*> via;
    std::set<DocumentObject*> visiting;
    std::function<double(DocumentObject*)> longest = [&](DocumentObject* obj) -> double {
        auto it = upto.find(obj);
        if (it != upto.end()) {
            return it->second;
        }
        if (!visiting.insert(obj).second) {
            return 0;
        }
        double best = 0;
        DocumentObject* from = nullptr;
        for (auto dep : reads[obj]) {
            const double d = longest(dep);
            if (d > best) {
                best = d;
                from = dep;
            }
        }
        visiting.erase(obj);
        via[obj] = from;
        return upto[obj] = best + cost[obj];
    };
    DocumentObject* end = nullptr;
    double most = 0;
    for (auto obj : all) {
        const double d = longest(obj);
        if (d > most) {
            most = d;
            end = obj;
        }
    }
    if (!end) {
        return 0;
    }
    std::vector<DocumentObject*> chain;  // from the end back to its start
    for (auto obj = end; obj; obj = via[obj]) {
        chain.push_back(obj);
    }
    auto sum = [&](const std::set<DocumentObject*>& part) {
        double c = 0;
        for (auto obj : part) {
            c += cost[obj];
        }
        return c;
    };
    // `part` and what it reads in `all`
    auto withReads = [&](std::set<DocumentObject*> part) {
        std::vector<DocumentObject*> stack(part.begin(), part.end());
        while (!stack.empty()) {
            auto obj = stack.back();
            stack.pop_back();
            for (auto dep : reads[obj]) {
                if (part.insert(dep).second) {
                    stack.push_back(dep);
                }
            }
        }
        return part;
    };
    double best = 0;
    std::set<DocumentObject*> after;  // the chain from the cut on, and what uses it
    for (auto cut : chain) {
        // Cut one earlier: `cut` and what uses it join what comes after
        std::vector<DocumentObject*> stack {cut};
        after.insert(cut);
        while (!stack.empty()) {
            auto obj = stack.back();
            stack.pop_back();
            for (auto user : users[obj]) {
                if (after.insert(user).second) {
                    stack.push_back(user);
                }
            }
        }
        std::set<DocumentObject*> rest;
        for (auto obj : all) {
            if (!after.count(obj)) {
                rest.insert(obj);
            }
        }
        if (rest.empty()) {
            break;  // earlier cuts take more still
        }
        std::set<DocumentObject*> a = withReads(after);
        std::set<DocumentObject*> b = withReads(rest);
        const double saves = total - std::max(sum(a), sum(b));
        if (saves > best) {
            best = saves;
            first = std::move(a);
            second = std::move(b);
        }
    }
    return best;
}

/** The parts of the recompute of `all` for at most `limit` workers, and the
 * seconds they are expected to save against one (docs/WorkerProcess.md sec
 * 44). The costliest part is what the result waits for: it is split in two
 * (splitOf) while that brings the costliest of them all down by `least`
 * seconds at least. One part, `all`, where nothing does.
 */
std::vector<std::set<DocumentObject*>> splitParts(const Document& doc,
                                                  const std::set<DocumentObject*>& all,
                                                  long limit, double least, double& saving,
                                                  std::set<DocumentObject*>& joined,
                                                  const std::set<std::string>& risky)
{
    saving = 0;
    joined.clear();
    std::vector<std::set<DocumentObject*>> parts {all};
    if (limit < 2 || !(least > 0)) {
        return parts;
    }
    Times& slot = times()[&doc];
    if (!slot.read) {
        readRecorded(doc, slot);
    }
    // An object's time, if one is known
    auto timeOf = [&](DocumentObject* obj, double& c) {
        return workerSeconds(slot, obj->getID(), c);
    };
    auto costOf = [&](const std::set<DocumentObject*>& part) {
        double c = 0;
        for (auto obj : part) {
            double t = 0;
            if (timeOf(obj, t)) {
                c += t;
            }
        }
        return c;
    };
    // `from` split while that saves `least` a step: the parts, and the
    // costliest part's time
    auto splitAll = [&](const std::set<DocumentObject*>& from,
                        std::vector<std::set<DocumentObject*>>& out) {
        out.assign(1, from);
        std::vector<double> costs {costOf(from)};
        while (static_cast<long>(out.size()) < limit) {
            const std::size_t worst = static_cast<std::size_t>(
                std::max_element(costs.begin(), costs.end()) - costs.begin());
            std::set<DocumentObject*> a;
            std::set<DocumentObject*> b;
            if (!(splitOf(doc, out[worst], a, b) > 0) || a.empty() || b.empty()) {
                break;
            }
            double others = 0;
            for (std::size_t k = 0; k < costs.size(); ++k) {
                if (k != worst) {
                    others = std::max(others, costs[k]);
                }
            }
            const double costA = costOf(a);
            const double costB = costOf(b);
            if (costs[worst] - std::max({others, costA, costB}) < least) {
                break;
            }
            out[worst] = std::move(a);
            costs[worst] = costA;
            out.push_back(std::move(b));
            costs.push_back(costB);
        }
        return *std::max_element(costs.begin(), costs.end());
    };
    const double whole = costOf(all);
    const double longest = splitAll(all, parts);
    // The joins (sec 59): cheap objects, each with a time known and none
    // that crashed a worker, all of whose users in `all` are joins too. An
    // assembly reads every part, and the part holding it holds everything
    // it reads; left out of the parts and made here as they are put in, it
    // lets what it gathers split. What comes after a join is a join, so no
    // part reads one
    const double cheap = App::WorkerParams::getJoinSeconds();
    if (cheap > 0) {
        std::map<DocumentObject*, std::vector<DocumentObject*>> users;
        for (auto obj : all) {
            for (auto dep : obj->getOutList()) {
                if (dep != obj && all.count(dep)) {
                    users[dep].push_back(obj);
                }
            }
        }
        std::set<DocumentObject*> joins;
        double here = 0;
        for (bool grew = true; grew;) {
            grew = false;
            for (auto obj : all) {
                double t = 0;
                if (joins.count(obj) || !timeOf(obj, t) || t > cheap
                    || (obj->getNameInDocument() && risky.count(obj->getNameInDocument()))) {
                    continue;
                }
                auto& u = users[obj];
                if (std::all_of(u.begin(), u.end(), [&](DocumentObject* o) {
                        return joins.count(o) > 0;
                    })) {
                    joins.insert(obj);
                    here += t;
                    grew = true;
                }
            }
        }
        std::set<DocumentObject*> rest;
        for (auto obj : all) {
            if (!joins.count(obj)) {
                rest.insert(obj);
            }
        }
        std::vector<std::set<DocumentObject*>> without;
        if (!joins.empty() && !rest.empty()) {
            const double after = splitAll(rest, without) + here;
            if (without.size() > 1 && longest - after >= least) {
                parts = std::move(without);
                joined = std::move(joins);
                saving = whole - after;
                return parts;
            }
        }
    }
    saving = whole - longest;
    return parts;
}

}  // namespace

namespace
{
bool trackingTimes = false;
}

void WorkerRecompute::trackTimes()
{
    if (trackingTimes) {
        return;
    }
    trackingTimes = true;
    // Each object's time is from the one before it was recomputed, or from
    // the recompute's start: the gaps add up to the recompute's. A recompute
    // under a hook is noted by the hook -- a worker's result put in, by the
    // worker's times
    static fastsignals::scoped_connection before =
        GetApplication().signalBeforeRecomputeDocument.connect([](const Document& doc) {
            Times& slot = times()[&doc];
            slot.last = std::chrono::steady_clock::now();
            slot.recomputing = true;
        });
    static fastsignals::scoped_connection after =
        GetApplication().signalRecomputed.connect([](const Document& doc) {
            times()[&doc].recomputing = false;
        });
    static fastsignals::scoped_connection each = GetApplication().signalRecomputedObject.connect(
        [](const Document& doc, const DocumentObject& obj) {
            const auto t = std::chrono::steady_clock::now();
            Times& slot = times()[&doc];
            if (!slot.recomputing) {
                return;
            }
            if (!RecomputeHook::of(doc)) {
                slot.seconds[obj.getID()] = std::chrono::duration<double>(t - slot.last).count();
                slot.workerNewer.erase(obj.getID());
            }
            slot.last = t;
        });
    static fastsignals::scoped_connection gone =
        GetApplication().signalDeleteDocument.connect([](const Document& doc) {
            times().erase(&doc);
        });
}

bool WorkerRecompute::risky(const Document& doc, const std::vector<DocumentObject*>& objs)
{
    State* s = stateOf(doc);
    if (!s || s->risky.empty()) {
        return false;
    }
    for (auto obj : reachOf(doc, objs)) {
        if (obj->getNameInDocument() && s->risky.count(obj->getNameInDocument())) {
            return true;
        }
    }
    return false;
}

bool WorkerRecompute::crashed(const DocumentObject& obj)
{
    std::string why;
    return refuseCrashed(obj, why);
}

int WorkerRecompute::crashRecord(const DocumentObject& obj)
{
    auto doc = obj.getDocument();
    State* s = doc ? stateOf(*doc) : nullptr;
    const char* name = obj.getNameInDocument();
    if (!s || !name) {
        return 0;
    }
    return (s->crashed.count(name) ? CrashRefused : 0) | (s->risky.count(name) ? CrashRisky : 0);
}

void WorkerRecompute::inheritCrashRecord(DocumentObject& copy, int record)
{
    auto doc = copy.getDocument();
    const char* name = copy.getNameInDocument();
    if (!doc || !name || !(record & (CrashRefused | CrashRisky))) {
        return;
    }
    // The record of the copy's own document: the two hooks of a recompute
    // here go by it (refuseCrashed, handOverRisky)
    State& s = stateFor(*doc);
    s.risky.insert(name);
    s.clean.erase(name);
    if (record & CrashRefused) {
        // Not tried in a worker to learn it again: it reads what its
        // original read when that crashed one
        const std::string why =
            "it is a copy of an object whose recompute crashed a worker process. It is not "
            "recomputed in this process, which it would crash too: change it, or what it uses, "
            "to have it tried again";
        s.crashed[name] = why;
        copy.setStatus(ObjectStatus::Error, true);
        doc->setErrorDescription(&copy, why.c_str());
    }
    changed(s);
}

void WorkerRecompute::noteSeconds(const DocumentObject& obj, double seconds)
{
    auto doc = obj.getDocument();
    if (doc && !RecomputeHook::of(*doc)) {
        Times& slot = times()[doc];
        slot.seconds[obj.getID()] = seconds;
        slot.workerNewer.erase(obj.getID());
    }
}

void WorkerRecompute::noteExecuted(const DocumentObject& obj, double seconds)
{
    auto doc = obj.getDocument();
    if (trackingTimes && doc && !RecomputeHook::of(*doc)) {
        times()[doc].executeHere[obj.getID()] = seconds;
    }
}

namespace
{
// Each thread its own: the clock stands on the thread that recomputes and
// counts that thread's writes. A property written on another thread while
// an execute() is timed here is none of this clock's, and cannot leave a
// count behind that it never takes back
thread_local double observedSeconds = 0;
thread_local int observerClocks = 0;
}  // namespace

WorkerRecompute::ObserverClock::ObserverClock(bool on)
    : on(on && trackingTimes)
{
    if (this->on) {
        outer = observedSeconds;
        observedSeconds = 0;
        ++observerClocks;
    }
}

WorkerRecompute::ObserverClock::~ObserverClock()
{
    if (on) {
        observedSeconds += outer;
        --observerClocks;
    }
}

double WorkerRecompute::ObserverClock::seconds() const
{
    return on ? observedSeconds : 0;
}

bool WorkerRecompute::ObserverClock::timing()
{
    return observerClocks > 0;
}

void WorkerRecompute::ObserverClock::note(double seconds)
{
    if (observerClocks > 0) {
        observedSeconds += seconds;
    }
}

double WorkerRecompute::expectedSeconds(const Document& doc,
                                        const std::vector<DocumentObject*>& objs, long* unknown)
{
    double total = 0;
    long missing = 0;
    Times& slot = times()[&doc];
    if (!slot.read) {
        readRecorded(doc, slot);
    }
    for (auto obj : reachOf(doc, objs)) {
        double seconds = 0;
        if (hereSeconds(slot, obj->getID(), seconds)) {
            total += seconds;
        }
        else {
            ++missing;
        }
    }
    if (unknown) {
        *unknown = missing;
    }
    return total;
}

double WorkerRecompute::tookSeconds(const DocumentObject& obj)
{
    const Document* doc = obj.getDocument();
    if (!doc) {
        return 0;
    }
    Times& slot = times()[doc];
    if (!slot.read) {
        readRecorded(*doc, slot);
    }
    double seconds = 0;
    hereSeconds(slot, obj.getID(), seconds);
    return seconds;
}

namespace
{
/** The first object of `doc` with a Python object this process could not
 * make because a module it needs is not there, said as a worker says it
 * (sec 72); empty for none. One the module rule refused is not counted:
 * nothing was tried, and a worker refuses or fails it by its own path
 * (sec 93); nor one whose import failed otherwise, or missed only what a
 * worker stands in for: the worker answers for itself (sec 98)
 */
std::string unmadeHere(const Document& doc)
{
    std::vector<Property*> props;
    for (auto obj : doc.getObjects()) {
        if (obj->isPreview()) {
            continue;
        }
        props.clear();
        obj->getPropertyList(props);
        for (auto prop : props) {
            auto py = freecad_cast<PropertyPythonObject*>(prop);
            if (!py) {
                continue;
            }
            const std::string error = py->restoreError();
            if (!error.empty()) {
                return std::string(obj->getFullName()) + " (" + py->unrestoredClass()
                    + "): its class is missing (" + error + ")";
            }
        }
    }
    return {};
}
}  // namespace

bool WorkerRecompute::start(Document& doc, const std::vector<DocumentObject*>& objs,
                            std::string* why, bool force)
{
    (void)registered;
    const double began = now();
    State& s = stateFor(doc);
    auto refuse = [&](const std::string& reason) {
        s.info.reason = reason;
        if (why) {
            *why = reason;
        }
        return false;
    };
    std::string reason;
    if (!WorkerPool::supported(&reason)) {
        // no pool made to say it (sec 89)
        WorkerPool::signalUnavailable(reason);
        return refuse(reason);
    }
    if (doc.testStatus(Document::Recomputing) || doc.isPerformingTransaction()) {
        return refuse("the document is busy");
    }
    if (making(s) || hasResult(s)) {
        return refuse("a recompute is with the workers already");
    }
    // As Document::recompute(): one not forced is not made at all, and the
    // result of one could not be put in
    if (!force && doc.testStatus(Document::SkipRecompute)) {
        return refuse("the document skips recomputes");
    }
    s.forced = force;
    s.diedUnsaid = false;
    if (!s.startingAgain) {
        s.retried = false;
        s.redo = false;
        s.followed = false;
    }
    s.whole = objs.empty();
    // What a recompute would reach: what is touched, or asked for, and
    // everything depending on it
    const std::set<DocumentObject*> all = reachOf(doc, objs);
    if (all.empty()) {
        return refuse("nothing to recompute");
    }
    // What reads a preview is made here: a worker's copy has none, and would
    // make it as if it had no link
    for (auto obj : all) {
        for (auto linked : obj->getOutList()) {
            if (linked && linked->isPreview()) {
                return refuse(std::string("'") + obj->Label.getValue() + "' links to the preview '"
                              + linked->Label.getValue() + "'");
            }
        }
    }
    // A Python object whose class this process could not make: made by
    // its base class here, and so by the worker, whose copy fails the same
    // import -- the pool tells it so (setup "unmadeHere"), and only a class
    // that fails in the worker alone makes the copy unfit (sec 72). Handed
    // over all the same, said once (sec 93 as amended, report 294: one such
    // object sent the whole recompute here, where it was made no better)
    const std::string unmade = unmadeHere(doc);
    if (!unmade.empty() && s.toldUnmade != unmade) {
        s.toldUnmade = unmade;
        Base::Console().warning("%s: %s; it is made by its base class\n", doc.Label.getValue(),
                                unmade.c_str());
    }
    WorkerPool* pool = WorkerPool::of(doc);
    // The document as it is now, if the pool's copy is not
    if (!pool->start()) {
        return refuse(pool->reason());
    }
    s.tables = pool->info().directory + "/tables";
    if (!Base::FileInfo(s.tables).createDirectories()) {
        return refuse("cannot make " + s.tables);
    }
    const bool meshes = App::WorkerParams::getRecomputeMeshes();
    // What this process does not execute is not executed there either: left
    // in the same error, not tried again on what crashed it (sec 34)
    json refused = json::object();
    for (auto& [crashed, why] : s.crashed) {
        refused[crashed] = why;
    }
    const std::string name = doc.getName();
    auto hasher = doc.getStringHasher();
    const bool contentIds = hasher && hasher->getContentIds();
    // One job of `part`: what it recomputes, what of it is touched here,
    // how the view meshes it, the numbers each gave so far (sec 36)
    s.info.wouldRunHere.clear();
    s.info.wouldRunThere.clear();
    auto jobOf = [&](const std::set<DocumentObject*>& part, std::vector<std::string>& names,
                     std::shared_ptr<WorkerPool::JobId> slot) {
        std::vector<std::string> touchedHere;
        std::vector<std::string> forcedHere;
        std::vector<std::string> passedHere;
        json touchedProps = json::object();
        json display = json::object();
        json numbers = json::object();
        json hints = json::object();
        for (auto obj : part) {
            names.emplace_back(obj->getNameInDocument());
            if (auto& hint = jobHint()) {
                std::string asked = hint(*obj);
                if (!asked.empty()) {
                    hints[obj->getNameInDocument()] = std::move(asked);
                }
            }
            if (wouldRun(*obj)) {
                s.info.wouldRunHere.emplace_back(obj->getNameInDocument());
            }
            auto given = doc.givenNumbers(*obj);
            if (!given.empty()) {
                json counts = json::array();
                for (auto& [kind, last] : given) {
                    counts.push_back(json::array({kind, last}));
                }
                numbers[obj->getNameInDocument()] = std::move(counts);
            }
            if (obj->isDueForRecompute()) {
                touchedHere.emplace_back(obj->getNameInDocument());
                const bool must = obj->mustRecompute();
                if (!must) {
                    // only touched, moved say: passed for what reads it, not
                    // made there either
                    passedHere.emplace_back(obj->getNameInDocument());
                }
                if (must && (obj->isRecomputeEnforced() || obj->isError())) {
                    forcedHere.emplace_back(obj->getNameInDocument());
                }
                else {
                    // only marked: its properties touched here, which the
                    // copy restores all touched
                    json props = json::array();
                    std::vector<Property*> list;
                    obj->getPropertyList(list);
                    for (auto prop : list) {
                        if (prop->isTouched()) {
                            props.push_back(prop->getName());
                        }
                    }
                    touchedProps[obj->getNameInDocument()] = std::move(props);
                }
            }
            // How the view here meshes it, for the worker to mesh it so
            if (Animation::displayHint) {
                std::string hint = Animation::displayHint(*obj);
                if (!hint.empty()) {
                    display[obj->getNameInDocument()] = hint;
                }
            }
        }
        WorkerPool::Job job;
        job.kind = RecomputeKind;
        job.writes = true;
        job.once = s.handingOver;
        job.tag = s.tag;
        job.reads = names;
        json view = json::object();
        if (auto& state = viewState()) {
            view = json::parse(state(), nullptr, false);
            if (view.is_discarded() || !view.is_object()) {
                view = json::object();
            }
        }
        job.inputs = json {{"objects", names},
                           {"run", s.run},
                           {"touched", touchedHere},
                           {"forced", forcedHere},
                           {"passed", passedHere},
                           {"touchedProperties", touchedProps},
                           {"display", meshes ? display : json::object()},
                           {"tables", s.tables},
                           {"contentIds", contentIds},
                           {"refused", refused},
                           {"numbers", numbers},
                           {"view", view},
                           {"hints", hints}}
                         .dump();
        job.done = [name, slot](WorkerPool::Result& r) { done(name, *slot, r); };
        return job;
    };
    // Parts where more workers save enough (secs 42, 44): one, the longest
    // chain of what it reaches and all after it; the others, the rest.  As
    // many parts as can run side by side NOW, not as the pool's limit
    // allows (sec 79): a part with no worker to run it waits for the
    // first part's worker, the halves run one after the other, and the
    // split is slower than the recompute whole
    static std::uint64_t runs = 0;
    s.run = ++runs;
    const int standing = pool->standingFree();
    const bool another = pool->startsAnother();
    const double least = App::WorkerParams::getSplitSeconds();
    int sideBySide = std::min(standing + (another ? 1 : 0), std::max(1, pool->info().limit));
    double saving = 0;
    std::set<DocumentObject*> joined;
    std::vector<std::set<DocumentObject*>> parts =
        splitParts(doc, all, sideBySide, least, saving, joined, s.risky);
    // A part that needs a worker not yet standing waits for its start
    // before it runs anything (sec 83): that worker is counted only when
    // what the split saves, less the start the pool has measured, still
    // clears SplitSeconds.  Not measured -- no worker of this pool has
    // started -- it is not counted
    s.info.splitStartWeighed = 0;
    if (another && static_cast<int>(parts.size()) > standing) {
        double start = pool->info().startSeconds;
        // Workers/WeighStartSeconds, a test's: the start weighed in place of
        // the one measured, so that a test's verdict does not turn on how
        // long a worker took to start on the box it runs on (a loaded one's
        // later starts ran past a margin read from an earlier one)
        const double given = App::WorkerParams::getWeighStartSeconds();
        if (given > 0) {
            start = given;
        }
        s.info.splitStartWeighed = start;
        if (start <= 0 || saving - start < least) {
            FC_LOG(doc.getName() << ": a split saving " << saving << " s not made over a worker "
                                 << "to be started, which takes " << start << " s");
            sideBySide = standing;
            parts = splitParts(doc, all, sideBySide, least, saving, joined, s.risky);
        }
    }
    s.info.splitWorkers = sideBySide;
    std::vector<std::string> names;
    std::vector<State::Part> made;
    if (parts.size() > 1) {
        std::vector<long> sizes;
        for (auto& part : parts) {
            std::vector<std::string> partNames;
            auto slot = std::make_shared<WorkerPool::JobId>(0);
            const WorkerPool::JobId id = pool->submit(jobOf(part, partNames, slot));
            if (!id) {
                if (!made.empty()) {
                    pool->cancel([&](const std::string& t) { return t == s.tag; });
                }
                return refuse(pool->reason().empty() ? std::string("not taken")
                                                     : pool->reason());
            }
            *slot = id;
            State::Part p;
            p.job = id;
            sizes.push_back(static_cast<long>(partNames.size()));
            p.names = std::move(partNames);
            made.push_back(std::move(p));
        }
        for (auto obj : all) {
            names.emplace_back(obj->getNameInDocument());
        }
        ++s.info.split;
        s.info.splitSaving = saving;
        s.info.splitObjects = sizes;
        s.info.splitJoins = static_cast<long>(joined.size());
        std::ostringstream ss;
        for (std::size_t k = 0; k < sizes.size(); ++k) {
            ss << (k ? (k + 1 == sizes.size() ? " and " : ", ") : "") << sizes[k];
        }
        FC_LOG(doc.getName() << ": a recompute split over " << sizes.size() << " workers, "
                             << ss.str() << " objects, " << joined.size()
                             << " joins made here, expected to save " << saving << " s");
    }
    else {
        auto slot = std::make_shared<WorkerPool::JobId>(0);
        const WorkerPool::JobId id = pool->submit(jobOf(all, names, slot));
        if (!id) {
            return refuse(pool->reason().empty() ? std::string("not taken") : pool->reason());
        }
        *slot = id;
        State::Part p;
        p.job = id;
        p.names = names;
        made.push_back(std::move(p));
    }
    s.parts = std::move(made);
    s.names = std::move(names);
    s.joined.clear();
    for (auto obj : joined) {
        s.joined.insert(obj->getNameInDocument());
    }
    s.info.reason.clear();
    s.info.faked.clear();
    s.startedAt = began;
    s.startSeconds = now() - began;
    s.resultAt = 0;
    ++s.info.started;
    changed(s);
    return true;
}

bool WorkerRecompute::running(const Document& doc)
{
    auto s = stateOf(doc);
    return s && (making(*s) || hasResult(*s) || s->again);
}

bool WorkerRecompute::wait(Document& doc, double seconds)
{
    const double began = now();
    for (;;) {
        State* s = stateOf(doc);
        if (!s) {
            return true;
        }
        if (hasResult(*s) && !making(*s) && safeNow(doc)) {
            apply(*s);
            continue;
        }
        if (s->again && safeNow(doc)) {
            startAgain(*s);
            continue;
        }
        if (!making(*s)) {
            return !hasResult(*s);
        }
        WorkerPool* pool = WorkerPool::of(doc, false);
        if (!pool) {
            dropJobs(*s);
            changed(*s);
            return true;
        }
        if (seconds >= 0 && now() - began >= seconds) {
            return false;
        }
        pool->poll(seconds == 0 ? 0 : 50);
    }
}

void WorkerRecompute::cancel(Document& doc, const std::string& why)
{
    State* s = stateOf(doc);
    if (s) {
        s->again = false;
        s->redo = false;
        s->retried = false;
    }
    if (!s || (!making(*s) && !hasResult(*s))) {
        return;
    }
    if (making(*s)) {
        if (auto pool = WorkerPool::of(doc, false)) {
            const std::string tag = s->tag;
            pool->cancel([&tag](const std::string& t) { return t == tag; });
        }
        dropJobs(*s);
    }
    dropFile(*s);
    ++s->info.cancelled;
    s->info.reason = why;
    changed(*s);
}

WorkerRecompute::Info WorkerRecompute::info(const Document& doc)
{
    auto s = stateOf(doc);
    return s ? s->info : Info();
}

WorkerRecompute::Progress WorkerRecompute::progress(const Document& doc)
{
    Progress p;
    State* s = stateOf(doc);
    if (!s) {
        return p;
    }
    p.running = running(doc);
    p.applying = s->applying;
    p.seconds = s->startedAt > 0 ? now() - s->startedAt : 0;
    std::set<WorkerPool::JobId> jobs;
    for (auto& part : s->parts) {
        ++p.parts;
        if (!part.file.empty()) {
            ++p.results;
        }
        if (part.job) {
            jobs.insert(part.job);
        }
    }
    auto pool = jobs.empty() ? nullptr : WorkerPool::of(const_cast<Document&>(doc), false);
    if (!pool) {
        return p;
    }
    const auto all = pool->progress();
    bool waiting = false;
    for (auto& w : all) {
        if (w.job && jobs.count(w.job)) {
            waiting = waiting || w.stage == WorkerPool::Progress::Stage::Queued;
            p.workers.push_back(w);
        }
    }
    // What a job waiting for a worker waits on: one starting, or opening
    // its copy
    if (waiting) {
        for (auto& w : all) {
            if (w.stage == WorkerPool::Progress::Stage::Starting
                || w.stage == WorkerPool::Progress::Stage::Opening) {
                p.workers.push_back(w);
            }
        }
    }
    return p;
}
