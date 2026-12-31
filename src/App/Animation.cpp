// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <fstream>
#include <functional>
#include <sstream>
#include <set>
#include <unordered_map>

#if defined(__APPLE__)
# include <malloc/malloc.h>
# include <mach/mach.h>
#elif defined(__GLIBC__)
# include <malloc.h>
#elif defined(_WIN32)
# include <windows.h>
# include <psapi.h>
#endif
#if !defined(_WIN32)
# include <unistd.h>
#endif

#include <Base/Console.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/PlacementPy.h>
#include <Base/QuantityPy.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/StringUtils.h>
#include <Base/Rotation.h>
#include <Base/RotationPy.h>
#include <Base/Tools.h>
#include <Base/VectorPy.h>
#include <Base/Writer.h>

#include "Animation.h"
#include "AnimationPy.h"
#include "AnimationWorkers.h"
#include "Application.h"
#include "AutoTransaction.h"
#include "WriteScope.h"
#include "Document.h"
#include "Expression.h"
#include "PropertyContainerPy.h"
#include "PropertyGeo.h"
#include "TransactionValue.h"

FC_LOG_LEVEL_INIT("Animation", true, true)

using namespace App;
using namespace App::Anim;

// --------------------------------------------------------------------------
// Names, numbers

namespace
{

const char* InterpNames[] = {"Constant", "Linear", "Bezier", "Easing", "Python"};
const char* EaseTypeNames[] = {"Quad", "Cubic", "Quart", "Quint", "Sine",
                               "Expo", "Circ",  "Elastic", "Back", "Bounce"};
const char* EaseModeNames[] = {"In", "Out", "InOut", "OutIn"};
const char* HandleNames[] = {"AutoClamped", "Auto", "Vector", "Aligned", "Free"};
const char* ExtrapNames[] = {"Constant", "Linear", "Cycle", "CycleOffset", "PingPong"};
const char* RotationNames[] = {"Shortest", "Turns", "Euler"};
const char* StateNames[] = {"Ok", "Unresolved", "Mismatch", "Driven", "Solved"};
const char* BlendNames[] = {"Replace", "Add"};
const char* StartNames[] = {"At", "After", "With", "Click"};
const char* LoopModes[] = {"Once", "Loop", "PingPong", nullptr};
const char* RecomputeModes[] = {"Touched", "Never", "Full", nullptr};

template<class E, std::size_t N>
E enumOf(const char* (&names)[N], const char* name, const char* what)
{
    for (std::size_t i = 0; i < N; ++i) {
        if (std::strcmp(names[i], name) == 0) {
            return static_cast<E>(i);
        }
    }
    FC_THROWM(Base::ValueError, "unknown " << what << " '" << name << "'");
}

template<class E, std::size_t N>
const char* nameOf(const char* (&names)[N], E value)
{
    auto i = static_cast<std::size_t>(value);
    return i < N ? names[i] : "?";
}

/// The shortest text that reads back as `v`
std::string number(double v)
{
    std::string text;
    for (int p = 15; p <= 17; ++p) {
        text = Base::StringUtils::printDouble('g', p, v);
        if (Base::StringUtils::toDouble(text.c_str()) == v) {
            break;
        }
    }
    return text;
}

std::string numbers(const std::vector<double>& v)
{
    std::string s;
    for (double d : v) {
        if (!s.empty()) {
            s += ' ';
        }
        s += number(d);
    }
    return s;
}

std::vector<double> parseNumbers(const char* s)
{
    std::vector<double> res;
    char* end = nullptr;
    for (;;) {
        double d = Base::StringUtils::toDouble(s, &end);
        if (end == s) {
            break;
        }
        res.push_back(d);
        s = end;
    }
    return res;
}

/// "S3 Q4": the groups of a layout, a letter for the kind and a size
std::string layoutText(const Layout& layout)
{
    std::string s;
    for (auto& g : layout.groups) {
        if (!s.empty()) {
            s += ' ';
        }
        s += "SDQC"[static_cast<int>(g.kind)];
        s += std::to_string(g.size);
    }
    return s;
}

void parseLayout(const char* s, Layout& layout)
{
    layout.clear();
    std::istringstream in(s);
    std::string word;
    while (in >> word) {
        const char* kinds = "SDQC";
        const char* k = std::strchr(kinds, word[0]);
        int size = std::atoi(word.c_str() + 1);
        if (!k || size <= 0) {
            FC_THROWM(Base::ValueError, "invalid animation layout '" << s << "'");
        }
        layout.groups.push_back({static_cast<Kind>(k - kinds), size});
    }
}

std::string saveText(const Property& prop)
{
    Base::StringWriter writer;
    prop.Save(writer);
    return writer.getString();
}

void restoreText(Property& prop, const std::string& text)
{
    std::istringstream in("<Value>" + text + "</Value>");
    Base::XMLReader reader("<animation>", in);
    reader.readElement("Value");
    prop.Restore(reader);
}

std::unique_ptr<Property> makeProperty(const std::string& type, const std::string& unit)
{
    Base::Type t = Base::Type::fromName(type.c_str());
    if (t.isBad() || !t.isDerivedFrom(Property::getClassTypeId())) {
        return {};
    }
    std::unique_ptr<Property> prop(static_cast<Property*>(t.createInstance()));
    if (auto q = freecad_dynamic_cast<PropertyQuantity>(prop.get())) {
        if (!unit.empty()) {
            q->setUnit(Base::Unit(unit));
        }
    }
    return prop;
}

/// Who holds a rest value for a property, for restValueOf()
std::unordered_map<const Property*, Animation*>& restOwners()
{
    static std::unordered_map<const Property*, Animation*> owners;
    return owners;
}

/// Holders of rest values that are not Animations (addRestProvider())
std::vector<Animation::RestProvider>& restProviders()
{
    static std::vector<Animation::RestProvider> providers;
    return providers;
}

/// The Animations recording: a view provider's every change asks, so the
/// answer when none is must cost nothing
/// The active Animations that keep their frames (Animation::cachingIn())
std::set<const Animation*>& cachers()
{
    static std::set<const Animation*> set;
    return set;
}

std::set<Animation*>& recorders()
{
    static std::set<Animation*> set;
    return set;
}

std::map<std::string, std::shared_ptr<AnimationTrackHandler>>& handlers()
{
    static std::map<std::string, std::shared_ptr<AnimationTrackHandler>> map;
    return map;
}

}  // namespace

const char* App::toString(AnimationTrackState state)
{
    return nameOf(StateNames, state);
}

const char* App::toString(AnimationStrip::Blend blend)
{
    return nameOf(BlendNames, blend);
}

const char* App::toString(AnimationStrip::Start start)
{
    return nameOf(StartNames, start);
}

void App::fromString(const char* name, AnimationStrip::Blend& blend)
{
    blend = enumOf<AnimationStrip::Blend>(BlendNames, name, "strip blend");
}

void App::fromString(const char* name, AnimationStrip::Start& start)
{
    start = enumOf<AnimationStrip::Start>(StartNames, name, "strip start");
}

#define ANIM_NAMES(_type, _names, _what)                                                       \
    const char* App::Anim::nameOf(_type value)                                                 \
    {                                                                                          \
        return ::nameOf(_names, value);                                                        \
    }                                                                                          \
    void App::Anim::fromName(const char* name, _type& value)                                   \
    {                                                                                          \
        value = enumOf<_type>(_names, name, _what);                                            \
    }

ANIM_NAMES(Interp, InterpNames, "interpolation")
ANIM_NAMES(EaseType, EaseTypeNames, "easing")
ANIM_NAMES(EaseMode, EaseModeNames, "easing mode")
ANIM_NAMES(HandleType, HandleNames, "handle type")
ANIM_NAMES(Extrap, ExtrapNames, "extrapolation")
ANIM_NAMES(RotationMode, RotationNames, "rotation mode")

// --------------------------------------------------------------------------
// AnimationTrack

int AnimationTrack::depth() const
{
    return std::max(0, target.numSubComponents() - 1);
}

std::string AnimationTrack::pathString() const
{
    if (kind == "Property") {
        return target.toString();
    }
    if (kind == "Strip") {
        return kind + ":" + strip.child;
    }
    return handlerData.empty() ? kind : kind + ":" + handlerData;
}

int AnimationTrack::find(double t) const
{
    auto it = std::lower_bound(keys.begin(), keys.end(), t - TimeEpsilon,
                               [](const AnimationKey& k, double v) { return k.key.t < v; });
    if (it != keys.end() && std::fabs(it->key.t - t) <= TimeEpsilon) {
        return static_cast<int>(it - keys.begin());
    }
    return -1;
}

int AnimationTrack::findId(int id) const
{
    for (std::size_t i = 0; i < keys.size(); ++i) {
        if (keys[i].id == id) {
            return static_cast<int>(i);
        }
    }
    return -1;
}

namespace
{

/// A Python span's eased progress: its expression evaluated by the
/// expression engine, as `(lambda u: (expr))(u)`, under the rules every
/// expression of the document runs by. An error is said once a text and
/// leaves the span linear.
double pythonSpan(const DocumentObject* owner, const Key& key, double u)
{
    if (key.python.empty()) {
        return u;
    }
    const std::string number = Base::StringUtils::printDouble('g', 17, u);
    const std::string text = "(lambda u: (" + key.python + "))(" + number + ")";
    try {
        Base::PyGILStateLocker lock;
        ExpressionPtr expr(Expression::parse(owner, text));
        if (!expr) {
            return u;
        }
        double v = anyToQuantity(expr->getValueAsAny(), "a number").getValue();
        if (std::isfinite(v)) {
            return v;
        }
    }
    catch (Base::Exception& e) {
        static std::set<std::string> said;
        if (said.insert(key.python).second) {
            FC_WARN("Python interpolation '" << key.python << "': " << e.what());
        }
    }
    return u;
}

}  // namespace

void AnimationTrack::makeCurve(Curve& curve) const
{
    curve.layout = layout;
    curve.before = before;
    curve.after = after;
    curve.keys.clear();
    curve.keys.reserve(keys.size());
    bool python = false;
    for (auto& k : keys) {
        curve.keys.push_back(k.key);
        python = python || k.key.interp == Interp::Python;
    }
    curve.python = nullptr;
    if (python) {
        auto owner = freecad_dynamic_cast<DocumentObject>(target.getOwner());
        curve.python = [owner](const Key& key, double u) {
            return pythonSpan(owner, key, u);
        };
    }
    curve.prepare();
}

bool AnimationTrack::operator==(const AnimationTrack& o) const
{
    return id == o.id && kind == o.kind && target == o.target && handlerData == o.handlerData
        && valueType == o.valueType && unit == o.unit && label == o.label && mute == o.mute
        && lock == o.lock && before == o.before && after == o.after && rotation == o.rotation
        && layout == o.layout && keys == o.keys && nextKeyId == o.nextKeyId
        && strip == o.strip;
}

// --------------------------------------------------------------------------
// AnimationTrackHandler

void AnimationTrackHandler::registerHandler(const char* kind,
                                            std::shared_ptr<AnimationTrackHandler> handler)
{
    if (handler) {
        handlers()[kind] = std::move(handler);
    }
    else {
        handlers().erase(kind);
    }
}

AnimationTrackHandler* AnimationTrackHandler::get(const std::string& kind)
{
    auto it = handlers().find(kind);
    return it == handlers().end() ? nullptr : it->second.get();
}

// --------------------------------------------------------------------------
// PropertyAnimationTracks

TYPESYSTEM_SOURCE(App::PropertyAnimationTracks, App::PropertyXLinkContainer)

PropertyAnimationTracks::PropertyAnimationTracks() = default;
PropertyAnimationTracks::~PropertyAnimationTracks() = default;

void PropertyAnimationTracks::setValues(std::vector<AnimationTrack>&& tracks, int nextId)
{
    aboutToSetValue();
    _tracks = std::move(tracks);
    _nextId = nextId;
    for (auto& t : _tracks) {
        _nextId = std::max(_nextId, t.id + 1);
    }
    hasSetValue();
}

const AnimationTrack* PropertyAnimationTracks::getTrack(int id) const
{
    for (auto& t : _tracks) {
        if (t.id == id) {
            return &t;
        }
    }
    return nullptr;
}

AnimationTrack* PropertyAnimationTracks::track(int id)
{
    for (auto& t : _tracks) {
        if (t.id == id) {
            return &t;
        }
    }
    FC_THROWM(Base::IndexError, "no animation track " << id);
}

const AnimationTrack* PropertyAnimationTracks::findTrack(const ObjectIdentifier& path) const
{
    const std::string& s = path.toString();
    for (auto& t : _tracks) {
        if (t.kind == "Property" && t.target.toString() == s) {
            return &t;
        }
    }
    return nullptr;
}

int PropertyAnimationTracks::addTrack(AnimationTrack&& t)
{
    if (t.kind == "Property" && findTrack(t.target)) {
        FC_THROWM(Base::ValueError, "a track on " << t.target.toString() << " exists");
    }
    aboutToSetValue();
    t.id = _nextId++;
    for (auto& k : t.keys) {
        if (k.id <= 0) {
            k.id = t.nextKeyId++;
        }
    }
    _tracks.push_back(std::move(t));
    int id = _tracks.back().id;
    hasSetValue();
    return id;
}

void PropertyAnimationTracks::removeTrack(int id)
{
    for (auto it = _tracks.begin(); it != _tracks.end(); ++it) {
        if (it->id == id) {
            aboutToSetValue();
            _tracks.erase(it);
            hasSetValue();
            return;
        }
    }
}

void PropertyAnimationTracks::moveTrack(int id, int index)
{
    for (std::size_t i = 0; i < _tracks.size(); ++i) {
        if (_tracks[i].id != id) {
            continue;
        }
        index = std::clamp(index, 0, static_cast<int>(_tracks.size()) - 1);
        if (index == static_cast<int>(i)) {
            return;
        }
        aboutToSetValue();
        AnimationTrack t = std::move(_tracks[i]);
        _tracks.erase(_tracks.begin() + static_cast<long>(i));
        _tracks.insert(_tracks.begin() + index, std::move(t));
        hasSetValue();
        return;
    }
}

int PropertyAnimationTracks::setKey(int trackId, AnimationKey&& key)
{
    track(trackId);  // throws when missing, before anything changes
    aboutToSetValue();
    auto& t = *track(trackId);
    int i = t.find(key.key.t);
    if (i >= 0) {
        key.id = t.keys[i].id;
        key.key.t = t.keys[i].key.t;
        t.keys[i] = std::move(key);
    }
    else {
        if (key.id <= 0 || t.findId(key.id) >= 0) {
            key.id = t.nextKeyId;
        }
        t.nextKeyId = std::max(t.nextKeyId, key.id + 1);
        auto it = std::upper_bound(
            t.keys.begin(), t.keys.end(), key.key.t,
            [](double v, const AnimationKey& k) { return v < k.key.t; });
        i = static_cast<int>(it - t.keys.begin());
        t.keys.insert(it, std::move(key));
    }
    int id = t.keys[i].id;
    hasSetValue();
    return id;
}

void PropertyAnimationTracks::removeKey(int trackId, int keyId)
{
    auto& t = *track(trackId);
    int i = t.findId(keyId);
    if (i < 0) {
        return;
    }
    aboutToSetValue();
    t.keys.erase(t.keys.begin() + i);
    hasSetValue();
}

void PropertyAnimationTracks::moveKeys(const std::vector<AnimationKeyRef>& refs, double dt)
{
    if (refs.empty() || dt == 0) {
        return;
    }
    for (auto& r : refs) {
        track(r.track);
    }
    aboutToSetValue();
    std::map<int, std::vector<int>> byTrack;
    for (auto& r : refs) {
        byTrack[r.track].push_back(r.key);
    }
    for (auto& [tid, ids] : byTrack) {
        auto& t = *track(tid);
        std::vector<AnimationKey> moved;
        for (auto it = t.keys.begin(); it != t.keys.end();) {
            if (std::find(ids.begin(), ids.end(), it->id) != ids.end()) {
                moved.push_back(std::move(*it));
                moved.back().key.t += dt;
                it = t.keys.erase(it);
            }
            else {
                ++it;
            }
        }
        // A key landing on another key's time replaces it, as in Blender
        for (auto& m : moved) {
            int i = t.find(m.key.t);
            if (i >= 0) {
                t.keys.erase(t.keys.begin() + i);
            }
            auto it = std::upper_bound(
                t.keys.begin(), t.keys.end(), m.key.t,
                [](double v, const AnimationKey& k) { return v < k.key.t; });
            t.keys.insert(it, std::move(m));
        }
    }
    hasSetValue();
}

void PropertyAnimationTracks::setInterp(const std::vector<AnimationKeyRef>& refs, Interp interp,
                                        const Easing* easing, const std::string* python)
{
    if (refs.empty()) {
        return;
    }
    for (auto& r : refs) {
        track(r.track);
    }
    aboutToSetValue();
    for (auto& r : refs) {
        auto& t = *track(r.track);
        int i = t.findId(r.key);
        if (i < 0) {
            continue;
        }
        t.keys[i].key.interp = interp;
        if (easing) {
            t.keys[i].key.easing = *easing;
        }
        if (python) {
            t.keys[i].key.python = *python;
        }
    }
    hasSetValue();
}

void PropertyAnimationTracks::setHandles(AnimationKeyRef ref, const Handle& left,
                                         const Handle& right)
{
    auto& t0 = *track(ref.track);
    if (t0.findId(ref.key) < 0) {
        FC_THROWM(Base::IndexError, "no key " << ref.key << " in track " << ref.track);
    }
    aboutToSetValue();
    auto& t = *track(ref.track);
    auto& k = t.keys[t.findId(ref.key)].key;
    k.left = left;
    k.right = right;
    hasSetValue();
}

void PropertyAnimationTracks::setTrackOptions(int trackId, const AnimationTrack& o)
{
    track(trackId);
    aboutToSetValue();
    auto& t = *track(trackId);
    t.label = o.label;
    t.mute = o.mute;
    t.lock = o.lock;
    t.before = o.before;
    t.after = o.after;
    if (t.kind == "Strip") {
        auto child = t.strip.child;
        t.strip = o.strip;
        t.strip.child = child;  // a strip's Animation is the strip
    }
    if (t.rotation != o.rotation || t.layout != o.layout) {
        // A new rotation mode comes with the keys' numbers in it
        t.rotation = o.rotation;
        t.layout = o.layout;
        t.keys = o.keys;
    }
    hasSetValue();
}

bool PropertyAnimationTracks::layoutOf(const std::string& valueType, RotationMode rotation,
                                       Layout& layout)
{
    layout.clear();
    layout.rotation = rotation;
    auto prop = makeProperty(valueType, std::string());
    return prop && prop->getAnimLayout(layout) && !layout.groups.empty();
}

void PropertyAnimationTracks::updateDeps()
{
    std::map<DocumentObject*, bool> deps;
    // The labels the paths name objects by: a relabel asks this property
    // to follow it (CopyOnLabelChange)
    std::vector<std::string> labels;
    auto owner = freecad_dynamic_cast<DocumentObject>(getContainer());
    for (auto& t : _tracks) {
        if (t.kind == "Strip" && owner && owner->getDocument()) {
            if (auto child = owner->getDocument()->getObject(t.strip.child.c_str())) {
                deps[child] = true;  // Hidden as the targets are
            }
            continue;
        }
        if (t.kind != "Property") {
            continue;
        }
        try {
            for (auto& [obj, props] : t.target.getDep(false, &labels)) {
                if (obj) {
                    deps[obj] = true;  // Hidden: no edge in the graph
                }
            }
        }
        catch (Base::Exception& e) {
            FC_LOG("no dependency for " << t.target.toString() << ": " << e.what());
        }
    }
    registerLabelReferences(std::move(labels));
    PropertyXLinkContainer::updateDeps(std::move(deps));
}

Property* PropertyAnimationTracks::CopyOnImportExternal(
    const std::map<std::string, std::string>& nameMap) const
{
    auto owner = freecad_dynamic_cast<DocumentObject>(getContainer());
    if (!owner || !owner->getDocument()) {
        return nullptr;
    }
    std::unique_ptr<PropertyAnimationTracks> copy;
    for (size_t i = 0; i < _tracks.size(); ++i) {
        const auto& t = _tracks[i];
        if (t.kind != "Property") {
            continue;
        }
        auto obj = t.target.getDocumentObject();
        if (!obj) {
            continue;
        }
        ObjectIdentifier::SubNameMap subNames;
        auto it = nameMap.find(obj->getExportName(true));
        if (it != nameMap.end()) {
            subNames.emplace(std::make_pair(obj, std::string()), it->second);
        }
        const std::string sub = t.target.getSubObjectName();
        if (!sub.empty()) {
            std::string imported = PropertyLinkBase::tryImportSubName(
                obj, sub.c_str(), owner->getDocument(), nameMap);
            if (!imported.empty()) {
                subNames.emplace(std::make_pair(obj, sub), std::move(imported));
            }
        }
        if (subNames.empty()) {
            continue;
        }
        if (!copy) {
            copy.reset(static_cast<PropertyAnimationTracks*>(Copy()));
        }
        copy->_tracks[i].target.importSubNames(subNames);
    }
    return copy.release();
}

Property* PropertyAnimationTracks::CopyOnLabelChange(DocumentObject* obj, const std::string& ref,
                                                     const char* newLabel) const
{
    // ref is the old label as "$label."
    if (ref.size() <= 2) {
        return nullptr;
    }
    std::unique_ptr<PropertyAnimationTracks> copy;
    for (size_t i = 0; i < _tracks.size(); ++i) {
        const auto& t = _tracks[i];
        if (t.kind != "Property") {
            continue;
        }
        std::vector<std::string> labels;
        t.target.getDepLabels(labels);
        const bool named = std::any_of(labels.begin(), labels.end(), [&ref](const auto& label) {
            return ref.compare(1, ref.size() - 2, label) == 0;
        });
        if (!named) {
            continue;
        }
        ObjectIdentifier target = t.target;
        if (!target.updateLabelReference(obj, ref, newLabel)) {
            continue;
        }
        if (!copy) {
            copy.reset(static_cast<PropertyAnimationTracks*>(Copy()));
        }
        copy->_tracks[i].target = target;
    }
    return copy.release();
}

Property* PropertyAnimationTracks::CopyOnLinkReplace(const DocumentObject* parent,
                                                     DocumentObject* oldObj,
                                                     DocumentObject* newObj) const
{
    std::unique_ptr<PropertyAnimationTracks> copy;
    for (size_t i = 0; i < _tracks.size(); ++i) {
        const auto& t = _tracks[i];
        if (t.kind != "Property") {
            continue;
        }
        ObjectIdentifier replaced;
        if (!t.target.replaceObject(replaced, parent, oldObj, newObj)) {
            continue;
        }
        if (!copy) {
            copy.reset(static_cast<PropertyAnimationTracks*>(Copy()));
        }
        copy->_tracks[i].target = replaced;
    }
    return copy.release();
}

void PropertyAnimationTracks::hasSetValue()
{
    auto owner = freecad_dynamic_cast<DocumentObject>(getContainer());
    if (owner && !owner->isRestoring() && !testFlag(LinkRestoring)) {
        updateDeps();
    }
    PropertyXLinkContainer::hasSetValue();
}

void PropertyAnimationTracks::afterRestore()
{
    PropertyXLinkContainer::afterRestore();
    updateDeps();
}

void PropertyAnimationTracks::getLinksTo(std::vector<ObjectIdentifier>& identifiers,
                                         DocumentObject* obj, const char*, bool all) const
{
    if (!all || !obj) {
        return;
    }
    for (auto& t : _tracks) {
        if (t.kind == "Property" && t.target.getDocumentObject() == obj) {
            identifiers.emplace_back(*this);
            return;
        }
    }
}

void PropertyAnimationTracks::onBreakLink(DocumentObject*)
{
    // Its tracks are kept: unresolved until an undo brings the object back
}

void PropertyAnimationTracks::Save(Base::Writer& writer) const
{
    writer.Stream() << writer.ind() << "<Tracks nextId=\"" << _nextId << "\" count=\""
                    << _tracks.size();
    if (hasXLinks()) {
        writer.Stream() << "\" xlink=\"1";
    }
    writer.Stream() << "\">\n";
    writer.incInd();
    if (hasXLinks()) {
        PropertyXLinkContainer::Save(writer);
    }
    for (auto& t : _tracks) {
        auto& s = writer.Stream();
        // An unresolved target has no persistent form: kept as it reads
        std::string target = t.target.toPersistentString();
        if (target.empty()) {
            target = t.target.toString();
        }
        s << writer.ind() << "<Track id=\"" << t.id << "\" kind=\"" << encodeAttribute(t.kind)
          << "\" target=\"" << encodeAttribute(target)
          << "\" valueType=\"" << encodeAttribute(t.valueType) << "\"";
        if (!t.unit.empty()) {
            s << " unit=\"" << encodeAttribute(t.unit) << "\"";
        }
        if (!t.label.empty()) {
            s << " label=\"" << encodeAttribute(t.label) << "\"";
        }
        if (!t.handlerData.empty()) {
            s << " handler=\"" << encodeAttribute(t.handlerData) << "\"";
        }
        if (t.mute) {
            s << " mute=\"1\"";
        }
        if (t.lock) {
            s << " lock=\"1\"";
        }
        if (t.kind == "Strip") {
            auto& st = t.strip;
            s << " child=\"" << encodeAttribute(st.child) << "\" start=\"" << toString(st.start)
              << "\" offset=\"" << number(st.offset) << "\" scale=\"" << number(st.scale)
              << "\" repeat=\"" << st.repeat << "\" reverse=\"" << (st.reverse ? 1 : 0)
              << "\" blend=\"" << toString(st.blend) << "\"";
        }
        s << " before=\"" << nameOf(ExtrapNames, t.before) << "\" after=\""
          << nameOf(ExtrapNames, t.after) << "\" rotation=\"" << nameOf(RotationNames, t.rotation)
          << "\" layout=\"" << layoutText(t.layout) << "\" nextKeyId=\"" << t.nextKeyId
          << "\" count=\"" << t.keys.size() << "\">\n";
        writer.incInd();
        for (auto& k : t.keys) {
            auto& key = k.key;
            s << writer.ind() << "<Key id=\"" << k.id << "\" t=\"" << number(key.t)
              << "\" interp=\"" << nameOf(InterpNames, key.interp) << "\"";
            if (key.interp == Interp::Easing) {
                s << " easing=\"" << nameOf(EaseTypeNames, key.easing.type) << "\" mode=\""
                  << nameOf(EaseModeNames, key.easing.mode) << "\" amplitude=\""
                  << number(key.easing.amplitude) << "\" period=\"" << number(key.easing.period)
                  << "\" overshoot=\"" << number(key.easing.overshoot) << "\"";
            }
            if (key.interp == Interp::Python) {
                s << " python=\"" << encodeAttribute(key.python) << "\"";
            }
            auto handle = [&](const char* side, const Handle& h) {
                if (h.type == HandleType::AutoClamped) {
                    return;
                }
                s << ' ' << side << "=\"" << nameOf(HandleNames, h.type) << "\"";
                if (h.type == HandleType::Aligned || h.type == HandleType::Free) {
                    s << ' ' << side << "dt=\"" << number(h.dt) << "\" " << side << "dv=\""
                      << numbers(h.dv) << "\"";
                }
            };
            handle("left", key.left);
            handle("right", key.right);
            if (t.stepped()) {
                s << " text=\"" << encodeAttribute(k.text) << "\"";
            }
            else {
                s << " v=\"" << numbers(key.v) << "\"";
            }
            s << "/>\n";
        }
        writer.decInd();
        s << writer.ind() << "</Track>\n";
    }
    writer.decInd();
    writer.Stream() << writer.ind() << "</Tracks>\n";
}

void PropertyAnimationTracks::Restore(Base::XMLReader& reader)
{
    auto owner = freecad_dynamic_cast<DocumentObject>(getContainer());
    reader.readElement("Tracks");
    int nextId = static_cast<int>(reader.getAttributeAsInteger("nextId"));
    auto count = reader.getAttributeAsUnsigned("count");
    if (reader.hasAttribute("xlink") && reader.getAttributeAsInteger("xlink")) {
        PropertyXLinkContainer::Restore(reader);
    }
    std::vector<AnimationTrack> tracks;
    tracks.reserve(Base::roomFor(count));
    for (unsigned long i = 0; i < count; ++i) {
        reader.readElement("Track");
        AnimationTrack t;
        t.id = static_cast<int>(reader.getAttributeAsInteger("id"));
        t.kind = reader.getAttribute("kind");
        const char* target = reader.getAttribute("target");
        if (t.kind == "Property" && owner) {
            try {
                t.target = ObjectIdentifier::parse(owner, target);
            }
            catch (Base::Exception& e) {
                FC_ERR(getFullName() << ": cannot read track target '" << target
                                          << "': " << e.what());
            }
        }
        t.valueType = reader.getAttribute("valueType");
        t.unit = reader.getAttribute("unit", "");
        t.label = reader.getAttribute("label", "");
        t.handlerData = reader.getAttribute("handler", "");
        t.mute = reader.getAttributeAsInteger("mute", "0") != 0;
        t.lock = reader.getAttributeAsInteger("lock", "0") != 0;
        if (t.kind == "Strip") {
            auto& st = t.strip;
            st.child = reader.getAttribute("child", "");
            fromString(reader.getAttribute("start", "After"), st.start);
            st.offset = reader.getAttributeAsFloat("offset", "0");
            st.scale = reader.getAttributeAsFloat("scale", "1");
            st.repeat = static_cast<int>(reader.getAttributeAsInteger("repeat", "1"));
            st.reverse = reader.getAttributeAsInteger("reverse", "0") != 0;
            fromString(reader.getAttribute("blend", "Replace"), st.blend);
        }
        t.before = enumOf<Extrap>(ExtrapNames, reader.getAttribute("before", "Constant"),
                                  "extrapolation");
        t.after = enumOf<Extrap>(ExtrapNames, reader.getAttribute("after", "Constant"),
                                 "extrapolation");
        t.rotation = enumOf<RotationMode>(RotationNames,
                                          reader.getAttribute("rotation", "Shortest"),
                                          "rotation mode");
        parseLayout(reader.getAttribute("layout", ""), t.layout);
        t.layout.rotation = t.rotation;
        t.nextKeyId = static_cast<int>(reader.getAttributeAsInteger("nextKeyId", "1"));
        auto keyCount = reader.getAttributeAsUnsigned("count", "0");
        int size = t.layout.size();
        for (unsigned long j = 0; j < keyCount; ++j) {
            reader.readElement("Key");
            AnimationKey k;
            k.id = static_cast<int>(reader.getAttributeAsInteger("id"));
            k.key.t = reader.getAttributeAsFloat("t");
            k.key.interp = enumOf<Interp>(InterpNames, reader.getAttribute("interp", "Linear"),
                                          "interpolation");
            if (reader.hasAttribute("easing")) {
                k.key.easing.type =
                    enumOf<EaseType>(EaseTypeNames, reader.getAttribute("easing"), "easing");
                k.key.easing.mode = enumOf<EaseMode>(
                    EaseModeNames, reader.getAttribute("mode", "InOut"), "easing mode");
                k.key.easing.amplitude = reader.getAttributeAsFloat("amplitude", "1");
                k.key.easing.period = reader.getAttributeAsFloat("period", "0.3");
                k.key.easing.overshoot = reader.getAttributeAsFloat("overshoot", "1.70158");
            }
            if (reader.hasAttribute("python")) {
                k.key.python = reader.getAttribute("python");
            }
            auto handle = [&](const std::string& side, Handle& h) {
                h.type = enumOf<HandleType>(
                    HandleNames, reader.getAttribute(side.c_str(), "AutoClamped"), "handle");
                if (reader.hasAttribute((side + "dt").c_str())) {
                    h.dt = reader.getAttributeAsFloat((side + "dt").c_str());
                    h.dv = parseNumbers(reader.getAttribute((side + "dv").c_str(), ""));
                }
            };
            handle("left", k.key.left);
            handle("right", k.key.right);
            if (t.stepped()) {
                k.text = reader.getAttribute("text", "");
            }
            else {
                k.key.v = parseNumbers(reader.getAttribute("v", ""));
                if (static_cast<int>(k.key.v.size()) != size) {
                    FC_ERR(getFullName() << ": key " << k.id << " of track " << t.id
                                              << " has " << k.key.v.size() << " numbers, not "
                                              << size);
                    k.key.v.resize(size, 0.0);
                }
            }
            t.nextKeyId = std::max(t.nextKeyId, k.id + 1);
            t.keys.push_back(std::move(k));
        }
        std::stable_sort(t.keys.begin(), t.keys.end(),
                         [](const AnimationKey& a, const AnimationKey& b) {
                             return a.key.t < b.key.t;
                         });
        reader.readEndElement("Track");
        tracks.push_back(std::move(t));
    }
    reader.readEndElement("Tracks");
    setValues(std::move(tracks), nextId);
}

Property* PropertyAnimationTracks::Copy() const
{
    auto p = new PropertyAnimationTracks;
    p->_tracks = _tracks;
    p->_nextId = _nextId;
    return p;
}

void PropertyAnimationTracks::Paste(const Property& from)
{
    auto& other = dynamic_cast<const PropertyAnimationTracks&>(from);
    std::vector<AnimationTrack> tracks = other._tracks;
    setValues(std::move(tracks), other._nextId);
}

bool PropertyAnimationTracks::isSame(const Property& other) const
{
    if (this == &other) {
        return true;
    }
    if (other.getTypeId() != getTypeId()) {
        return false;
    }
    auto& o = static_cast<const PropertyAnimationTracks&>(other);
    return _nextId == o._nextId && _tracks == o._tracks;
}

unsigned int PropertyAnimationTracks::getMemSize() const
{
    std::size_t size = sizeof(*this);
    for (auto& t : _tracks) {
        size += sizeof(t) + t.keys.size() * sizeof(AnimationKey);
        for (auto& k : t.keys) {
            size += k.key.v.size() * sizeof(double) + k.text.size();
        }
    }
    return static_cast<unsigned int>(size);
}

PyObject* PropertyAnimationTracks::getPyObject()
{
    Py::List list;
    for (auto& t : _tracks) {
        Py::Dict d;
        d.setItem("Id", Py::Long(t.id));
        d.setItem("Kind", Py::String(t.kind));
        d.setItem("Path", Py::String(t.pathString()));
        d.setItem("ValueType", Py::String(t.valueType));
        d.setItem("Label", Py::String(t.label));
        d.setItem("Mute", Py::Boolean(t.mute));
        d.setItem("Lock", Py::Boolean(t.lock));
        d.setItem("Extrapolation", Py::TupleN(Py::String(nameOf(ExtrapNames, t.before)),
                                              Py::String(nameOf(ExtrapNames, t.after))));
        d.setItem("Rotation", Py::String(nameOf(RotationNames, t.rotation)));
        Py::List keys;
        for (auto& k : t.keys) {
            keys.append(Py::TupleN(Py::Long(k.id), Py::Float(k.key.t),
                                   Py::String(nameOf(InterpNames, k.key.interp))));
        }
        d.setItem("Keys", keys);
        list.append(d);
    }
    return Py::new_reference_to(list);
}

void PropertyAnimationTracks::setPyObject(PyObject*)
{
    FC_THROWM(Base::TypeError, "tracks are edited by the Animation's methods (addKey, ...)");
}

// --------------------------------------------------------------------------
// Animation

struct Animation::Target
{
    AnimationTrackState state = AnimationTrackState::Unresolved;
    DocumentObject* obj = nullptr;          ///< the object the path names
    PropertyContainer* container = nullptr; ///< obj, or its view provider
    Property* prop = nullptr;               ///< whose value the track is (part of)
    Property* pathProp = nullptr;           ///< what the path resolves to
    int depth = 0;                          ///< components after prop: 0 for a whole track
};

struct Animation::Rest
{
    DocumentObject* obj = nullptr;
    std::unique_ptr<Property> rest;     ///< the design's value
    std::unique_ptr<Property> written;  ///< what the last evaluation left; null: the
                                        ///< value now is the design's
    bool touched = false;               ///< whether obj was touched before
    /// The pose a transaction was just given the rest value in place of:
    /// a placement's, whose object's shape is recorded next
    std::unique_ptr<Property> recorded;
    /// That shape at rest, what the transaction records for it
    std::map<const Property*, std::unique_ptr<Property>> geometry;
};

/// What the recompute of a frame wrote, to put back the next time
struct Animation::Frame
{
    struct Value
    {
        DocumentObject* obj;
        Property* prop;
        std::unique_ptr<Property> value;
    };
    std::vector<Value> values;
    /// Every object the frame's recompute could have dealt with: touched
    /// before it, recomputed by it, or written by it. A replay stands only
    /// when nothing outside these is touched.
    std::set<DocumentObject*> scope;
    /// Those of them the recompute left untouched
    std::vector<DocumentObject*> clean;
    std::size_t bytes = 0;
    std::uint64_t used = 0;
    double cost = 0;            ///< seconds its recompute took
    bool measured = false;      ///< bytes is what the heap grew by, not an estimate
    /// Where the values are on disk, once written there; they are in
    /// memory as well unless `spilled`
    std::string file;
    std::size_t fileBytes = 0;
    bool spilled = false;
    /// A frame a worker made (docs/Animation.md sec 4.2): its element maps
    /// name the strings of the worker's table, read through this one, and
    /// its values start `offset` bytes into the file
    StringHasherRef table;
    std::uint64_t offset = 0;
    /// The strings its values name, under the ids the worker gave them
    /// from its lease (docs/WorkerProcess.md sec 15), taken in as they are
    /// at each read; `byId` false for a worker that sent none
    std::vector<StringHasher::Row> rows;
    bool byId = false;
};

/// A value of a frame showAt() held back (docs/WorkerProcess.md sec 16):
/// a copy of the frame's in memory, or what was read of it from disk
struct Animation::Owed
{
    DocumentObject* obj = nullptr;
    std::unique_ptr<Property> value;
    CapturedValue captured;
    /// The worker's table, when its strings come in by content
    StringHasherRef table;
};

namespace
{

double secondsNow()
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

/// What the process has allocated and not freed, or 0 where the platform
/// does not say. What a frame kept really costs is the difference of two
/// of these: a property's own getMemSize() counts a shape's geometry by
/// the size of its classes, which leaves out its curves' poles, its
/// pcurves, its mesh and its element map -- 15 KB said of a frame that
/// holds 3 MB (docs/Animation.md sec 4).
std::size_t heapInUse()
{
#if defined(__APPLE__)
    malloc_statistics_t stats {};
    malloc_zone_statistics(nullptr, &stats);
    return stats.size_in_use;
#elif defined(__GLIBC__)
# if __GLIBC_PREREQ(2, 33)
    auto info = mallinfo2();
# else
    auto info = mallinfo();
# endif
    return static_cast<std::size_t>(info.uordblks) + static_cast<std::size_t>(info.hblkhd);
#elif defined(_WIN32)
    PROCESS_MEMORY_COUNTERS_EX counters {};
    if (GetProcessMemoryInfo(GetCurrentProcess(),
                             reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&counters),
                             sizeof(counters))) {
        return static_cast<std::size_t>(counters.PrivateUsage);
    }
    return 0;
#else
    return 0;
#endif
}

long cacheLimit(const char* name, long preset)
{
    return GetApplication()
        .GetParameterGroupByPath("User parameter:BaseApp/Preferences/Animation")
        ->GetInt(name, preset);
}

}  // namespace

/// What a frame's recompute does, as it does it
struct Animation::Capture
{
    std::vector<std::pair<DocumentObject*, Property*>> written;
    std::set<const Property*> seen;
    std::set<DocumentObject*> scope;
};

PROPERTY_SOURCE(App::Animation, App::DocumentObject)

fastsignals::signal<void(const Animation&)> Animation::signalCacheChanged;

Animation::Animation()
{
    ADD_PROPERTY_TYPE(Tracks, (), "Animation", Prop_NoRecompute, "Every track and key");
    ADD_PROPERTY_TYPE(Time, (0.0), "Animation", Prop_NoRecompute,
                      "The time shown. Setting it evaluates the tracks");
    Time.setStatus(Property::NoModify, true);
    ADD_PROPERTY_TYPE(Start, (0.0), "Animation", Prop_NoRecompute, "Where the play range starts");
    ADD_PROPERTY_TYPE(End, (0.0), "Animation", Prop_NoRecompute,
                      "Where the play range ends; 0 for the last key's time");
    ADD_PROPERTY_TYPE(FrameRate, (30.0), "Animation", Prop_NoRecompute,
                      "Frames per second of playing and of export");
    ADD_PROPERTY_TYPE(Speed, (1.0), "Animation", Prop_NoRecompute, "Playing speed");
    Loop.setEnums(LoopModes);
    ADD_PROPERTY_TYPE(Loop, (0L), "Animation", Prop_NoRecompute, "What playing does at the end");
    Recompute.setEnums(RecomputeModes);
    ADD_PROPERTY_TYPE(Recompute, (0L), "Animation", Prop_NoRecompute,
                      "Touched: recompute what each frame touches.\n"
                      "Never: update the view only.\n"
                      "Full: recompute the whole document each frame");
    ADD_PROPERTY_TYPE(Exclude, (), "Animation", Prop_NoRecompute,
                      "Paths Record never keys; '*' patterns allowed");
    ADD_PROPERTY_TYPE(Active, (false), "Animation", Prop_NoRecompute,
                      "The document's playing Animation: at most one");
    Active.setStatus(Property::NoModify, true);
    ADD_PROPERTY_TYPE(Recording, (false), "Animation",
                      PropertyType(Prop_Transient | Prop_NoPersist | Prop_NoRecompute),
                      "Key every property changed");
    Recording.setStatus(Property::NoModify, true);
    ADD_PROPERTY_TYPE(Cache, (false), "Animation", Prop_NoRecompute,
                      "Keep what each frame recomputes to, and put it back the next\n"
                      "time the frame is shown instead of recomputing it. Any change\n"
                      "of the design drops the frames kept");
}

Animation::~Animation()
{
    // Nothing is written back: the document is going, and its file was
    // saved with the rest values
    auto& owners = restOwners();
    for (auto& v : _rest) {
        owners.erase(v.first);
    }
    recorders().erase(this);
    cachers().erase(this);
    _workers.reset();
    for (auto& [index, frame] : _frames) {
        if (!frame->file.empty()) {
            if (std::string path = framePath(*frame); !path.empty()) {
                Base::FileInfo(path).deleteFile();
            }
        }
    }
}

std::string Animation::framePath(const Frame& frame) const
{
    // By its name alone: the directory moves with the document's
    // transient directory when the document is saved under another name
    if (frame.file.empty()) {
        return {};
    }
    std::string dir = cacheDir();
    return dir.empty() ? std::string() : dir + "/" + frame.file;
}

DocumentObjectExecReturn* Animation::execute()
{
    return DocumentObject::StdReturn;
}

ObjectIdentifier Animation::parsePath(const std::string& path) const
{
    return ObjectIdentifier::parse(this, path);
}

bool Animation::resolve(const AnimationTrack& track, Target& target) const
{
    target = Target();
    if (track.kind == "Strip") {
        auto doc = getDocument();
        auto child = doc ? doc->getObject(track.strip.child.c_str()) : nullptr;
        if (child && child->isDerivedFrom(Animation::getClassTypeId()) && child != this) {
            target.state = AnimationTrackState::Ok;
            return true;
        }
        return false;
    }
    if (track.kind != "Property") {
        if (AnimationTrackHandler::get(track.kind)) {
            target.state = AnimationTrackState::Ok;
            return true;
        }
        return false;
    }
    auto obj = track.target.getDocumentObject();
    if (!obj || !obj->isAttachedToDocument() || obj->isRemoving()) {
        return false;
    }
    int ptype = 0;
    auto prop = track.target.getProperty(&ptype);
    if (!prop) {
        return false;
    }
    target.obj = obj;
    target.container = obj;
    target.pathProp = prop;
    target.prop = prop;
    auto comps = track.target.getPropertyComponents(1);
    target.depth = static_cast<int>(comps.size());
    // ViewObject is a pseudo property of a path (ObjectIdentifier answers
    // the object's Label in its place); the other pseudo ones, _shape and
    // the like, are no values to animate
    bool viewObject = prop == &obj->ViewObject;
    if (ptype != 0) {
        viewObject = track.target.getPropertyComponent(0).getName() == "ViewObject";
        if (!viewObject) {
            return false;
        }
    }
    if (viewObject) {
        if (comps.empty() || !comps[0].isSimple()) {
            return false;
        }
        // A view provider's property: the property itself, for its codec
        // and its rest value, not the Python object that reaches it
        Base::PyGILStateLocker lock;
        Py::Object vo = obj->ViewObject.getValue();
        if (!PyObject_TypeCheck(vo.ptr(), &PropertyContainerPy::Type)) {
            return false;
        }
        auto container = static_cast<PropertyContainerPy*>(vo.ptr())->getPropertyContainerPtr();
        auto vprop = container ? container->getPropertyByName(comps[0].getName().c_str())
                               : nullptr;
        if (!vprop) {
            return false;
        }
        target.container = container;
        target.prop = vprop;
        target.depth = static_cast<int>(comps.size()) - 1;
        target.pathProp = nullptr;
    }
    target.state = AnimationTrackState::Ok;
    if (target.depth == 0 && !track.valueType.empty()) {
        if (track.valueType != target.prop->getTypeId().getName()) {
            target.state = AnimationTrackState::Mismatch;
            return false;
        }
        if (!track.stepped()) {
            Layout now;
            now.rotation = track.rotation;
            if (!target.prop->getAnimLayout(now) || now != track.layout) {
                target.state = AnimationTrackState::Mismatch;  // a list of another size
                return false;
            }
        }
    }
    if (target.container == obj) {
        const char* name = target.prop->getName();
        for (auto& v : obj->ExpressionEngine.getExpressions()) {
            if (name && v.first.getPropertyName() == name) {
                target.state = AnimationTrackState::Driven;
                break;
            }
        }
        // The placement of a part an Assembly places: the solver writes it
        // too (3.11), a piece of it or the whole
        if (target.state == AnimationTrackState::Ok && name
            && std::strcmp(name, "Placement") == 0
            && target.prop->isDerivedFrom<PropertyPlacement>() && placementSolved(*obj)) {
            target.state = AnimationTrackState::Solved;
        }
    }
    return true;
}

namespace
{
std::vector<std::function<bool(const DocumentObject&)>>& placementSolvers()
{
    static std::vector<std::function<bool(const DocumentObject&)>> solvers;
    return solvers;
}
}  // namespace

void Animation::addPlacementSolver(std::function<bool(const DocumentObject&)> solves)
{
    placementSolvers().push_back(std::move(solves));
}

bool Animation::placementSolved(const DocumentObject& obj)
{
    for (auto& solves : placementSolvers()) {
        try {
            if (solves(obj)) {
                return true;
            }
        }
        catch (Base::Exception& e) {
            FC_LOG("placement solver: " << e.what());
        }
    }
    return false;
}

AnimationTrackState Animation::state(int trackId) const
{
    auto track = Tracks.getTrack(trackId);
    if (!track) {
        FC_THROWM(Base::IndexError, "no animation track " << trackId);
    }
    Target target;
    resolve(*track, target);
    return target.state;
}

int Animation::trackOf(const ObjectIdentifier& path, bool create)
{
    if (auto t = Tracks.findTrack(path)) {
        return t->id;
    }
    if (!create) {
        FC_THROWM(Base::ValueError, "no animation track on " << path.toString());
    }
    AnimationTrack track;
    track.target = path;
    Target target;
    if (!resolve(track, target)) {
        FC_THROWM(Base::ValueError, "cannot animate " << path.toString() << ": "
                                                      << path.resolveErrorString());
    }
    if (target.obj == this) {
        FC_THROWM(Base::ValueError, "an Animation does not animate itself");
    }
    if (target.prop->testStatus(Property::Immutable)
        || target.prop->testStatus(Property::ReadOnly)
        || (target.container->getPropertyType(target.prop) & Prop_ReadOnly)) {
        FC_THROWM(Base::ValueError, "cannot animate read-only " << path.toString());
    }
    if (target.depth == 0) {
        track.valueType = target.prop->getTypeId().getName();
        track.layout.rotation = track.rotation;
        if (!target.prop->getAnimLayout(track.layout)) {
            track.layout.clear();  // stepped
        }
    }
    else {
        Base::PyGILStateLocker lock;
        Py::Object value;
        try {
            value = pyObjectFromAny(target.pathProp ? target.pathProp->getPathValue(path)
                                                     : path.getValue(true));
        }
        catch (Py::Exception&) {
            Base::PyException::ThrowException();
        }
        PyObject* v = value.ptr();
        if (PyObject_TypeCheck(v, &Base::QuantityPy::Type)) {
            track.valueType = PropertyQuantity::getClassTypeId().getName();
            track.unit = static_cast<Base::QuantityPy*>(v)->getQuantityPtr()->getUnit().getString();
        }
        else if (PyBool_Check(v)) {
            FC_THROWM(Base::TypeError,
                      "cannot animate " << path.toString() << ": a part that is a bool");
        }
        else if (PyFloat_Check(v)) {
            track.valueType = PropertyFloat::getClassTypeId().getName();
        }
        else if (PyLong_Check(v)) {
            track.valueType = PropertyInteger::getClassTypeId().getName();
        }
        else if (PyObject_TypeCheck(v, &Base::VectorPy::Type)) {
            track.valueType = PropertyVector::getClassTypeId().getName();
        }
        else if (PyObject_TypeCheck(v, &Base::RotationPy::Type)) {
            track.valueType = PropertyRotation::getClassTypeId().getName();
        }
        else if (PyObject_TypeCheck(v, &Base::PlacementPy::Type)) {
            track.valueType = PropertyPlacement::getClassTypeId().getName();
        }
        else {
            FC_THROWM(Base::TypeError, "cannot animate " << path.toString() << ": a part of type "
                                                         << Py_TYPE(v)->tp_name);
        }
        PropertyAnimationTracks::layoutOf(track.valueType, track.rotation, track.layout);
    }
    return Tracks.addTrack(std::move(track));
}

int Animation::handlerTrackOf(const std::string& kind, const std::string& hint, bool create)
{
    auto handler = AnimationTrackHandler::get(kind);
    if (!handler) {
        FC_THROWM(Base::RuntimeError, "no handler of " << kind << " tracks here");
    }
    std::string data = handler->newTrackData(hint);
    for (auto& t : Tracks.getValues()) {
        if (t.kind == kind && t.handlerData == data) {
            return t.id;
        }
    }
    if (!create) {
        FC_THROWM(Base::ValueError, "no " << kind << " track " << data);
    }
    AnimationTrack track;
    track.kind = kind;
    track.handlerData = data;
    track.valueType = kind;
    if (!handler->layout(track, track.layout)) {
        FC_THROWM(Base::ValueError, "no " << kind << " track " << data);
    }
    track.rotation = track.layout.rotation;
    return Tracks.addTrack(std::move(track));
}

bool Animation::readValue(const AnimationTrack& track, const Target& target, PyObject* value,
                          AnimationKey& key) const
{
    if (value == Py_None) {
        value = nullptr;
    }
    Base::PyGILStateLocker lock;
    try {
        if (target.depth == 0) {
            const Property* src = target.prop;
            std::unique_ptr<Property> temp;
            if (value) {
                temp.reset(target.prop->Copy());
                temp->setPyObject(value);
                src = temp.get();
            }
            if (track.stepped()) {
                key.text = saveText(*src);
                return true;
            }
            return src->getAnimValue(track.layout, key.key.v);
        }
        auto temp = makeProperty(track.valueType, track.unit);
        if (!temp) {
            return false;
        }
        if (value) {
            temp->setPyObject(value);
        }
        else {
            Py::Object v = pyObjectFromAny(target.pathProp
                                               ? target.pathProp->getPathValue(track.target)
                                               : track.target.getValue(true));
            temp->setPyObject(v.ptr());
        }
        return temp->getAnimValue(track.layout, key.key.v);
    }
    catch (Py::Exception&) {
        Base::PyException::ThrowException();
    }
    return false;
}

int Animation::setKey(int trackId, double t, PyObject* value, const Interp* interp,
                      const Easing* easing)
{
    auto track = Tracks.getTrack(trackId);
    if (!track) {
        FC_THROWM(Base::IndexError, "no animation track " << trackId);
    }
    if (track->kind != "Property") {
        auto handler = AnimationTrackHandler::get(track->kind);
        if (!handler) {
            FC_THROWM(Base::RuntimeError, "no handler of " << track->kind << " tracks here");
        }
        AnimationKey key;
        key.key.t = t;
        int i = track->find(t);
        if (i >= 0) {
            key.key = track->keys[i].key;
            key.key.v.clear();
        }
        if (value && value != Py_None) {
            Base::PyGILStateLocker lock;
            // A track of one number takes the number; any number, an int too
            auto number = [](PyObject* item) {
                double v = PyFloat_AsDouble(item);
                if (v == -1.0 && PyErr_Occurred()) {
                    throw Py::Exception();
                }
                return v;
            };
            if (PyNumber_Check(value) && !PySequence_Check(value)) {
                key.key.v.push_back(number(value));
            }
            else {
                Py::Sequence seq(value);
                for (Py_ssize_t j = 0; j < seq.size(); ++j) {
                    key.key.v.push_back(number(seq[j].ptr()));
                }
            }
        }
        else if (!handler->read(*this, *track, key.key.v)) {
            FC_THROWM(Base::RuntimeError, "cannot read " << handler->describe(*track));
        }
        if (static_cast<int>(key.key.v.size()) != track->layout.size()) {
            FC_THROWM(Base::ValueError, handler->describe(*track) << " takes "
                                        << track->layout.size() << " numbers");
        }
        if (interp) {
            key.key.interp = *interp;
        }
        if (easing) {
            key.key.easing = *easing;
        }
        return Tracks.setKey(trackId, std::move(key));
    }
    Target target;
    if (!resolve(*track, target)) {
        FC_THROWM(Base::ValueError, "cannot key " << track->target.toString() << ": "
                                                  << App::toString(target.state));
    }
    AnimationKey key;
    key.key.t = t;
    int i = track->find(t);
    if (i >= 0) {
        // The options stay with a key replaced
        key.key = track->keys[i].key;
        key.key.v.clear();
    }
    if (!readValue(*track, target, value, key)) {
        FC_THROWM(Base::TypeError, "cannot read a value of " << track->target.toString());
    }
    if (interp) {
        key.key.interp = *interp;
    }
    if (easing) {
        key.key.easing = *easing;
    }
    return Tracks.setKey(trackId, std::move(key));
}

void Animation::setRotationMode(int trackId, RotationMode mode)
{
    auto track = Tracks.getTrack(trackId);
    if (!track) {
        FC_THROWM(Base::IndexError, "no animation track " << trackId);
    }
    if (track->rotation == mode) {
        return;
    }
    AnimationTrack t = *track;
    t.rotation = mode;
    Target target;
    std::unique_ptr<Property> temp;
    if (resolve(*track, target) && target.depth == 0) {
        temp.reset(target.prop->Copy());
    }
    else if (track->depth() > 0 || !track->stepped()) {
        temp = makeProperty(track->valueType, track->unit);
    }
    if (!track->stepped()) {
        if (!temp) {
            FC_THROWM(Base::TypeError, "cannot convert the keys of " << track->target.toString());
        }
        t.layout.clear();
        t.layout.rotation = mode;
        temp->getAnimLayout(t.layout);
        for (auto& k : t.keys) {
            std::vector<double> v;
            if (!temp->setAnimValue(track->layout, k.key.v) || !temp->getAnimValue(t.layout, v)) {
                FC_THROWM(Base::TypeError,
                          "cannot convert the keys of " << track->target.toString());
            }
            k.key.v = std::move(v);
            // Handles are per number, and the numbers are others now
            k.key.left.dv.clear();
            k.key.right.dv.clear();
        }
    }
    Tracks.setTrackOptions(trackId, t);
}

Animation::Rest& Animation::restOf(const Target& target)
{
    auto& r = _rest[target.prop];
    if (!r) {
        r = std::make_unique<Rest>();
        r->obj = target.obj;
        r->touched = target.obj->isTouched();
        restOwners()[target.prop] = this;
    }
    // The value now is the design's unless it is what was last written:
    // somebody else wrote it since -- an edit, an undo, a recompute
    if (!r->rest || !r->written || !r->written->isSame(*target.prop)) {
        r->rest.reset(target.prop->Copy());
    }
    return *r;
}

const Property* Animation::restValueOf(const Property& prop)
{
    if (WriteScope::causes() & WriteCause::Animation) {
        return nullptr;
    }
    auto& owners = restOwners();
    auto it = owners.find(&prop);
    if (it == owners.end()) {
        if (auto geometry = restGeometryOf(prop)) {
            return geometry;
        }
        for (auto& provider : restProviders()) {
            if (auto rest = provider(prop)) {
                return rest;
            }
        }
        return nullptr;
    }
    auto rit = it->second->_rest.find(&prop);
    if (rit == it->second->_rest.end()) {
        return nullptr;
    }
    auto& r = *rit->second;
    const Property* res = nullptr;
    if (r.rest && r.written && r.written->isSame(prop)) {
        res = r.rest.get();
        r.recorded.reset(r.written->Copy());
    }
    // What is written next is the design's: the next evaluation takes it
    // as the rest value
    r.written.reset();
    return res;
}

const Property* Animation::restGeometryOf(const Property& prop)
{
    // A shape placed by its object's placement (a Part feature's): the
    // placement's edit moves it, so it is recorded after the placement, with
    // the pose on show still its own
    auto geometry = dynamic_cast<const PropertyGeometry*>(&prop);
    auto obj = geometry ? dynamic_cast<DocumentObject*>(prop.getContainer()) : nullptr;
    auto placement = obj ? obj->getPropertyByName("Placement") : nullptr;
    auto& owners = restOwners();
    auto it = placement ? owners.find(placement) : owners.end();
    if (it == owners.end()) {
        return nullptr;
    }
    auto rit = it->second->_rest.find(placement);
    if (rit == it->second->_rest.end()) {
        return nullptr;
    }
    auto& r = *rit->second;
    auto pose = dynamic_cast<const PropertyPlacement*>(r.recorded.get());
    auto rest = dynamic_cast<const PropertyPlacement*>(r.rest.get());
    if (!pose || !rest
        || !Base::Placement(geometry->getTransform()).isSame(pose->getValue(), 1e-12)) {
        return nullptr;
    }
    auto& copy = r.geometry[&prop];
    copy.reset(prop.Copy());
    static_cast<PropertyGeometry*>(copy.get())->setTransform(rest->getValue().toMatrix());
    return copy.get();
}

void Animation::addRestProvider(RestProvider provider)
{
    if (provider) {
        restProviders().push_back(std::move(provider));
    }
}

const Property* Animation::heldRestValue(const Property& prop)
{
    if (WriteScope::causes() & WriteCause::Animation) {
        return nullptr;
    }
    auto& owners = restOwners();
    auto it = owners.find(&prop);
    if (it == owners.end()) {
        // Posed by something that is not an Animation (an exploded view):
        // a provider's answer is the rest while its pose is on show, and
        // asking it changes nothing
        for (auto& provider : restProviders()) {
            if (auto rest = provider(prop)) {
                return rest;
            }
        }
        return nullptr;
    }
    auto rit = it->second->_rest.find(&prop);
    if (rit == it->second->_rest.end()) {
        return nullptr;
    }
    auto& r = *rit->second;
    return r.rest && r.written && r.written->isSame(prop) ? r.rest.get() : nullptr;
}

void Animation::dropRest(const DocumentObject* obj, const Property* prop)
{
    auto& owners = restOwners();
    for (auto it = _rest.begin(); it != _rest.end();) {
        if (it->first == prop || (obj && it->second->obj == obj)) {
            owners.erase(it->first);
            it = _rest.erase(it);
        }
        else {
            ++it;
        }
    }
}

void Animation::writeTrack(const AnimationTrack& track, const Target& target, double t)
{
    if (track.stepped()) {
        // The last key at or before t, else the first
        auto it = std::upper_bound(
            track.keys.begin(), track.keys.end(), t + TimeEpsilon,
            [](double v, const AnimationKey& k) { return v < k.key.t; });
        const auto& key = it == track.keys.begin() ? *it : *(it - 1);
        if (saveText(*target.prop) != key.text) {
            restoreText(*target.prop, key.text);
        }
        return;
    }
    Curve curve;
    track.makeCurve(curve);
    std::vector<double> nums;
    if (!curve.evaluate(t, nums)) {
        return;
    }
    if (target.depth == 0) {
        if (!target.prop->setAnimValue(track.layout, nums)) {
            FC_THROWM(Base::TypeError, "cannot write " << target.prop->getFullName());
        }
        return;
    }
    auto temp = makeProperty(track.valueType, track.unit);
    if (!temp || !temp->setAnimValue(track.layout, nums)) {
        FC_THROWM(Base::TypeError, "cannot write " << track.target.toString());
    }
    Base::PyGILStateLocker lock;
    try {
        Py::Object v(temp->getPyObject(), true);
        // A view provider's piece through the path itself: its owner's
        // path rules are the document object's
        if (target.pathProp) {
            target.pathProp->setPathValue(track.target, pyObjectToAny(v));
        }
        else {
            track.target.setValue(pyObjectToAny(v));
        }
    }
    catch (Py::Exception&) {
        Base::PyException::ThrowException();
    }
}

namespace
{

/// Whether two values of a layout are the same, a quaternion and its
/// negative being one rotation
bool sameNumbers(const Layout& layout, const std::vector<double>& a, const std::vector<double>& b)
{
    if (a.size() != b.size()) {
        return false;
    }
    auto close = [](double x, double y) {
        return std::fabs(x - y) <= 1e-7 * (1.0 + std::fabs(x) + std::fabs(y));
    };
    std::size_t i = 0;
    for (auto& g : layout.groups) {
        bool same = true;
        bool negated = g.kind == Kind::Quaternion;
        for (int j = 0; j < g.size && i + j < a.size(); ++j) {
            same = same && close(a[i + j], b[i + j]);
            negated = negated && close(a[i + j], -b[i + j]);
        }
        if (!same && !negated) {
            return false;
        }
        i += static_cast<std::size_t>(g.size);
    }
    return true;
}

/// A shell pattern, '*' and '?'
bool globMatch(const char* p, const char* s)
{
    if (*p == 0) {
        return *s == 0;
    }
    if (*p == '*') {
        return globMatch(p + 1, s) || (*s && globMatch(p, s + 1));
    }
    if (*s && (*p == '?' || *p == *s)) {
        return globMatch(p + 1, s + 1);
    }
    return false;
}

}  // namespace

Animation::KeyState Animation::keyState(const ObjectIdentifier& path) const
{
    auto track = Tracks.findTrack(path);
    if (!track || track->keys.empty()) {
        return KeyState::None;
    }
    double t = Time.getValue();
    KeyState res = track->find(t) >= 0 ? KeyState::Keyed : KeyState::Animated;
    // Changed only means something while the pose is on show
    Target target;
    if (!Active.getValue() || !resolve(*track, target) || !_rest.count(target.prop)) {
        return res;
    }
    // A whole track under part tracks is not the value on show by itself
    std::string prefix = track->target.toString() + ".";
    for (auto& other : Tracks.getValues()) {
        if (!other.keys.empty() && !other.mute
            && other.target.toString().compare(0, prefix.size(), prefix) == 0) {
            return res;
        }
    }
    try {
        AnimationKey now;
        if (!readValue(*track, target, nullptr, now)) {
            return res;
        }
        if (track->stepped()) {
            auto it = std::upper_bound(
                track->keys.begin(), track->keys.end(), t + TimeEpsilon,
                [](double v, const AnimationKey& k) { return v < k.key.t; });
            const auto& key = it == track->keys.begin() ? *it : *(it - 1);
            return key.text == now.text ? res : KeyState::Changed;
        }
        Curve curve;
        track->makeCurve(curve);
        std::vector<double> nums;
        if (curve.evaluate(t, nums) && !sameNumbers(track->layout, nums, now.key.v)) {
            return KeyState::Changed;
        }
    }
    catch (Base::Exception&) {
    }
    return res;
}

int Animation::keyNow(const ObjectIdentifier& path)
{
    // No evaluation between the keys: it would put the pieces back on
    // their curves before they are read. One after, when not Record's.
    bool outer = !_recordingKey;
    struct Restore
    {
        bool& flag;
        bool old;
        ~Restore()
        {
            flag = old;
        }
    } restore {_recordingKey, _recordingKey};
    _recordingKey = true;
    double t = Time.getValue();
    int id = trackOf(path, true);
    int key = setKey(id, t, nullptr);
    // The part tracks of the same property whose piece moved: without
    // their keys, applied after the whole, they would undo the pose just
    // keyed
    std::string prefix = path.toString() + ".";
    std::vector<int> parts;
    for (auto& other : Tracks.getValues()) {
        if (other.id != id && other.target.toString().compare(0, prefix.size(), prefix) == 0) {
            parts.push_back(other.id);
        }
    }
    for (int part : parts) {
        auto track = Tracks.getTrack(part);
        if (!track || track->keys.empty() || track->stepped()) {
            continue;
        }
        Target target;
        if (!resolve(*track, target)) {
            continue;
        }
        AnimationKey now;
        if (!readValue(*track, target, nullptr, now)) {
            continue;
        }
        Curve curve;
        track->makeCurve(curve);
        std::vector<double> nums;
        if (curve.evaluate(t, nums) && !sameNumbers(track->layout, nums, now.key.v)) {
            setKey(part, t, nullptr);
        }
    }
    if (outer && Active.getValue()) {
        _recordingKey = false;
        evaluate();
    }
    return key;
}

bool Animation::recordSkips(const DocumentObject& obj, const Property& prop, bool view) const
{
    if (&obj == this || obj.isDerivedFrom(Animation::getClassTypeId()) || !prop.getName()
        || obj.getDocument() != getDocument()) {
        return true;
    }
    auto type = prop.getType();
    if ((type & (Prop_Output | Prop_Transient | Prop_NoPersist | Prop_ReadOnly | Prop_Hidden))
        || prop.testStatus(Property::Output) || prop.testStatus(Property::Transient)
        || prop.testStatus(Property::PropNoPersist) || prop.testStatus(Property::ReadOnly)
        || prop.testStatus(Property::Hidden) || prop.testStatus(Property::Immutable)) {
        return true;
    }
    if (&prop == &obj.Label || &prop == &obj.Label2 || &prop == &obj.ExpressionEngine
        || &prop == &obj.ViewObject || prop.isDerivedFrom(PropertyLinkBase::getClassTypeId())) {
        return true;
    }
    // A view provider sets many of its own as it goes (a display mode, what
    // is selectable): what has numbers or a colour is a pose, Visibility the
    // one switch that is
    Layout viewLayout;
    if (view && !prop.getAnimLayout(viewLayout)
        && std::strcmp(prop.getName(), "Visibility") != 0) {
        return true;
    }
    Layout layout;
    if (!prop.getAnimLayout(layout) && !prop.isDerivedFrom(PropertyBool::getClassTypeId())
        && !prop.isDerivedFrom(PropertyEnumeration::getClassTypeId())) {
        return true;  // a shape, a string: not what a pose is made of
    }
    std::string path = std::string(obj.getNameInDocument()) + (view ? ".ViewObject." : ".")
        + prop.getName();
    for (auto& pattern : Exclude.getValues()) {
        if (globMatch(pattern.c_str(), path.c_str()) || globMatch(pattern.c_str(), prop.getName())) {
            return true;
        }
    }
    return false;
}

void Animation::onBeforeRecord(const DocumentObject& obj, const Property& prop, bool view)
{
    auto doc = getDocument();
    if (!Recording.getValue() || !Active.getValue() || _recordingKey || _evaluating
        || !doc || !(doc->writeEffects(prop) & WriteEffect::Key)
        || recordSkips(obj, prop, view)) {
        return;
    }
    // The value before the edit is the design's: kept as the rest value,
    // the edit being a pose
    auto& r = _rest[&prop];
    if (!r) {
        r = std::make_unique<Rest>();
        r->obj = const_cast<DocumentObject*>(&obj);
        r->touched = obj.isTouched();
        r->rest.reset(prop.Copy());
        restOwners()[&prop] = this;
    }
    else if (!r->written || !r->written->isSame(prop)) {
        r->rest.reset(prop.Copy());
    }
    r->written.reset(prop.Copy());
}

void Animation::onRecord(const DocumentObject& obj, const Property& prop, bool view)
{
    auto doc = getDocument();
    if (!Recording.getValue() || !Active.getValue() || _recordingKey || _evaluating
        || !doc || !(doc->writeEffects(prop) & WriteEffect::Key)
        || recordSkips(obj, prop, view)) {
        return;
    }
    Base::FlagToggler<bool> flag(_recordingKey);
    try {
        keyNow(parsePath(std::string(obj.getNameInDocument()) + (view ? ".ViewObject." : ".")
                         + prop.getName()));
    }
    catch (Base::Exception& e) {
        FC_ERR(getFullName() << ": cannot record " << prop.getFullName() << ": " << e.what());
        return;
    }
    // What it holds now is the pose keyed, not the design
    auto it = _rest.find(&prop);
    if (it != _rest.end()) {
        it->second->written.reset(prop.Copy());
    }
}

namespace
{
/// The view property a change is being made to: one set in turn while it
/// changes is the view provider's doing, not the user's, and not keyed
const Property* viewChanging = nullptr;
}  // namespace

void Animation::recordViewBefore(const DocumentObject& owner, const Property& prop)
{
    if (recorders().empty() || (WriteScope::causes() & WriteCause::Animation)) {
        return;
    }
    if (viewChanging && viewChanging != &prop) {
        return;
    }
    viewChanging = &prop;
    for (auto anim : std::vector<Animation*>(recorders().begin(), recorders().end())) {
        if (anim->getDocument() == owner.getDocument()) {
            anim->onBeforeRecord(owner, prop, true);
        }
    }
}

void Animation::recordViewAfter(const DocumentObject& owner, const Property& prop)
{
    if (recorders().empty() || (WriteScope::causes() & WriteCause::Animation)
        || viewChanging != &prop) {
        return;
    }
    viewChanging = nullptr;
    for (auto anim : std::vector<Animation*>(recorders().begin(), recorders().end())) {
        if (anim->getDocument() == owner.getDocument()) {
            anim->onRecord(owner, prop, true);
        }
    }
}

double Animation::nextKeyTime(bool forward) const
{
    double t = Time.getValue();
    double best = t;
    bool found = false;
    for (auto& track : Tracks.getValues()) {
        for (auto& k : track.keys) {
            double kt = k.key.t;
            if (forward ? kt > t + TimeEpsilon : kt < t - TimeEpsilon) {
                if (!found || (forward ? kt < best : kt > best)) {
                    best = kt;
                    found = true;
                }
            }
        }
    }
    return best;
}

void Animation::writeTrackAdd(const AnimationTrack& track, const Target& target, double t,
                              const Property& from)
{
    Curve curve;
    track.makeCurve(curve);
    std::vector<double> value;
    std::vector<double> cur;
    if (!curve.evaluate(t, value) || !from.getAnimValue(track.layout, cur)
        || cur.size() != value.size()) {
        writeTrack(track, target, t);
        return;
    }
    const auto& base = track.keys.front().key.v;
    std::size_t i = 0;
    for (auto& g : track.layout.groups) {
        auto n = static_cast<std::size_t>(g.size);
        if (g.kind == Kind::Scalar || g.kind == Kind::Colour) {
            for (std::size_t j = i; j < i + n; ++j) {
                cur[j] += value[j] - base[j];
            }
        }
        else if (g.kind == Kind::Quaternion) {
            // The turn from the first key to now, after what is below
            Base::Rotation q(value[i], value[i + 1], value[i + 2], value[i + 3]);
            Base::Rotation q0(base[i], base[i + 1], base[i + 2], base[i + 3]);
            Base::Rotation c(cur[i], cur[i + 1], cur[i + 2], cur[i + 3]);
            Base::Rotation r = (q * q0.inverse()) * c;
            r.getValue(cur[i], cur[i + 1], cur[i + 2], cur[i + 3]);
        }
        // A direction is not added to: what is below stands
        i += n;
    }
    if (target.depth == 0) {
        target.prop->setAnimValue(track.layout, cur);
    }
}

std::vector<Animation::StripSpan> Animation::stripSpans() const
{
    std::vector<StripSpan> res;
    // A file whose strips play each other: no deeper than this
    static thread_local int depth = 0;
    if (depth > 8) {
        return res;
    }
    struct Deeper
    {
        Deeper()
        {
            ++depth;
        }
        ~Deeper()
        {
            --depth;
        }
    } deeper;
    auto doc = getDocument();
    double prevStart = Start.getValue();
    double prevEnd = Start.getValue();
    for (auto& t : Tracks.getValues()) {
        if (t.kind != "Strip") {
            continue;
        }
        auto child = doc ? freecad_dynamic_cast<Animation>(doc->getObject(t.strip.child.c_str()))
                         : nullptr;
        if (!child || child == this) {
            continue;
        }
        StripSpan span;
        span.track = t.id;
        span.child = child;
        span.childStart = child->Start.getValue();
        span.length = std::max(0.0, child->endTime() - span.childStart);
        switch (t.strip.start) {
        case AnimationStrip::At:
            span.start = t.strip.offset;
            break;
        case AnimationStrip::With:
            span.start = prevStart + t.strip.offset;
            break;
        default:
            span.start = prevEnd + t.strip.offset;
            break;
        }
        span.end = span.start
            + span.length * std::max(1e-9, t.strip.scale) * std::max(1, t.strip.repeat);
        if (span.length > TimeEpsilon) {
            res.push_back(span);
        }
        prevStart = span.start;
        prevEnd = span.end;
    }
    return res;
}

std::vector<double> Animation::clickPoints() const
{
    std::vector<double> res;
    for (auto& span : stripSpans()) {
        auto t = Tracks.getTrack(span.track);
        if (t && t->strip.start == AnimationStrip::Click) {
            res.push_back(span.start);
        }
    }
    return res;
}

int Animation::addStrip(Animation* child, const AnimationStrip& options)
{
    if (!child || child == this || child->getDocument() != getDocument()) {
        FC_THROWM(Base::ValueError, "a strip is another Animation of the same document");
    }
    // A strip of a strip of this one would play this one inside itself
    std::vector<const Animation*> todo {child};
    for (std::size_t i = 0; i < todo.size() && i < 64; ++i) {
        for (auto& span : todo[i]->stripSpans()) {
            if (span.child == this) {
                FC_THROWM(Base::ValueError, child->getFullName() << " plays " << getFullName());
            }
            todo.push_back(span.child);
        }
    }
    AnimationTrack track;
    track.kind = "Strip";
    track.valueType = "Strip";
    track.strip = options;
    track.strip.child = child->getNameInDocument();
    return Tracks.addTrack(std::move(track));
}

void Animation::evaluate()
{
    evaluateAt(Time.getValue());
}

void Animation::evaluateAt(double t)
{
    auto doc = getDocument();
    if (!doc || !Active.getValue()) {
        return;
    }
    if (_evaluating || doc->isPerformingTransaction() || doc->testStatus(Document::Restoring)) {
        _pending = true;
        return;
    }
    _pending = false;
    if (_workers) {
        // What came from the workers while a recompute ran
        _workers->adoptArrived();
    }
    Base::FlagToggler<bool> flag(_evaluating);
    WriteScope animated(WriteCause::Animation);

    struct Item
    {
        const AnimationTrack* track;
        Target target;
        double time;   ///< in the time of the Animation the track is of
        int layer;     ///< 0 this one's own, then each strip's in turn
        bool add;      ///< of an Add strip
    };
    // Grouped by property, in the timeline's order; in a group by layer --
    // this Animation's own tracks, then each strip's -- and in a layer the
    // whole track first, then the parts, shorter paths first
    // (docs/Animation.md 3.4, 7)
    std::vector<std::vector<Item>> groups;
    std::map<const Property*, std::size_t> index;
    int layers = 0;
    std::function<void(const Animation*, double, int, bool, int)> collect =
        [&](const Animation* owner, double time, int layer, bool add, int depth) {
            for (auto& track : owner->Tracks.getValues()) {
                if (track.mute || track.keys.empty() || track.kind == "Strip") {
                    continue;
                }
                Item item {&track, {}, time, layer, add};
                if (!resolve(track, item.target)) {
                    continue;
                }
                if (track.kind != "Property") {
                    auto handler = AnimationTrackHandler::get(track.kind);
                    Curve curve;
                    track.makeCurve(curve);
                    std::vector<double> nums;
                    if (handler && curve.evaluate(time, nums)) {
                        try {
                            handler->write(*this, track, nums);
                        }
                        catch (Base::Exception& e) {
                            FC_ERR(getFullName() << ": " << handler->describe(track) << ": "
                                                 << e.what());
                        }
                    }
                    continue;
                }
                auto res = index.emplace(item.target.prop, groups.size());
                if (res.second) {
                    groups.emplace_back();
                }
                groups[res.first->second].push_back(std::move(item));
            }
            // Its strips, each at its own time; one of them before its start
            // plays nothing, after its end holds its last pose
            if (depth > 8) {
                return;
            }
            for (auto& span : owner->stripSpans()) {
                auto st = owner->Tracks.getTrack(span.track);
                if (!st || st->mute || span.child == this || time < span.start - TimeEpsilon) {
                    continue;
                }
                double local = (time - span.start) / std::max(1e-9, st->strip.scale);
                double total = span.length * std::max(1, st->strip.repeat);
                double phase;
                if (local >= total) {
                    phase = span.length;
                }
                else {
                    phase = std::fmod(local, span.length);
                }
                if (st->strip.reverse) {
                    phase = span.length - phase;
                }
                collect(span.child, span.childStart + phase, ++layers,
                        st->strip.blend == AnimationStrip::Add, depth + 1);
            }
        };
    collect(this, t, 0, false, 0);
    for (auto& group : groups) {
        std::stable_sort(group.begin(), group.end(), [](const Item& a, const Item& b) {
            return a.layer != b.layer ? a.layer < b.layer : a.target.depth < b.target.depth;
        });
        auto& first = group.front().target;
        Rest& rest = restOf(first);
        // The rest value as it stands before this frame's writes, for an
        // Add strip to add to
        std::unique_ptr<Property> restValue;
        for (auto& item : group) {
            if (item.add) {
                restValue.reset(rest.rest->Copy());
                break;
            }
        }
        bool written = false;
        for (auto& item : group) {
            try {
                if (item.add && item.target.depth == 0 && !item.track->stepped()) {
                    // Onto what is below this frame, or onto the rest value
                    writeTrackAdd(*item.track, item.target, item.time,
                                  written ? *item.target.prop : *restValue);
                }
                else {
                    writeTrack(*item.track, item.target, item.time);
                }
                written = true;
            }
            catch (Base::Exception& e) {
                FC_ERR(getFullName() << ": track " << item.track->target.toString() << ": "
                                     << e.what());
            }
        }
        rest.written.reset(first.prop->Copy());
    }
    // An expression reading this Animation's Time drives what it is in
    for (auto obj : getInList()) {
        if (obj && obj != this && obj->isAttachedToDocument()) {
            obj->touch();
        }
    }
    if (doc->testStatus(Document::Recomputing)) {
        return;
    }
    if (Recompute.getValue() == RecomputeFull) {
        for (auto obj : doc->getObjects()) {
            obj->touch();
        }
    }
    else if (Recompute.getValue() != RecomputeTouched) {
        return;
    }
    if (_frameOut) {
        // In a worker: the frame goes to a file for the process that asked
        Capture capture;
        for (auto obj : doc->getObjects()) {
            if (obj->isTouched()) {
                capture.scope.insert(obj);
            }
        }
        double began = secondsNow();
        _capture = &capture;
        int res = -1;
        try {
            res = doc->recompute();
        }
        catch (...) {
            _capture = nullptr;
            throw;
        }
        _capture = nullptr;
        if (res >= 0) {
            writeFrameFile(*_frameOut, capture, secondsNow() - began);
        }
        else {
            _frameOut->error = "the recompute failed";
        }
        return;
    }
    long frame = 0;
    if (!isCaching() || !frameAt(t, frame)) {
        settle();  // a recompute reads what was held back
        doc->recompute();
        return;
    }
    if (_workers) {
        // What a worker is making is waited for, not made twice; what is
        // queued for one is made here and taken off the queue
        _workers->claim(frame);
    }
    if (replayFrame(frame)) {
        if (!_showing) {
            settle();  // what this frame did not put back of the last one shown
        }
        return;
    }
    settle();
    Capture capture;
    for (auto obj : doc->getObjects()) {
        if (obj->isTouched()) {
            capture.scope.insert(obj);
        }
    }
    int res = -1;
    double began = secondsNow();
    _capture = &capture;
    try {
        res = doc->recompute();
    }
    catch (...) {
        _capture = nullptr;
        throw;
    }
    _capture = nullptr;
    if (res >= 0) {
        storeFrame(frame, capture, secondsNow() - began);
    }
}

bool Animation::isCaching() const
{
    return Cache.getValue() && Recompute.getValue() != RecomputeNever;
}

bool Animation::cachingIn(const Document* doc)
{
    for (auto anim : cachers()) {
        if (!doc || anim->getDocument() == doc) {
            return true;
        }
    }
    return false;
}

bool Animation::frameAt(double t, long& frame) const
{
    double rate = FrameRate.getValue();
    if (rate <= 0) {
        return false;
    }
    double at = (t - Start.getValue()) * rate;
    frame = std::lround(at);
    return std::fabs(at - static_cast<double>(frame)) < TimeEpsilon * rate;
}

bool Animation::replayFrame(long index)
{
    auto it = _frames.find(index);
    if (it == _frames.end()) {
        return false;
    }
    auto doc = getDocument();
    Frame& frame = *it->second;
    // Something is touched that this frame's recompute never met: what it
    // kept is not the whole of what a recompute would do now
    for (auto obj : doc->getObjects()) {
        if (obj->isTouched() && !frame.scope.count(obj)) {
            return false;
        }
    }
    if (frame.spilled) {
        if (!loadFrame(frame)) {
            FC_WARN(getFullName() << ": frame " << index << " not read back from "
                                  << frame.file);
            dropFrame(index);
            return false;
        }
    }
    else {
        for (auto& v : frame.values) {
            try {
                if (defers(*v.prop)) {
                    auto owed = std::make_unique<Owed>();
                    owed->obj = v.obj;
                    owed->value.reset(v.value->Copy());
                    _owed[v.prop] = std::move(owed);
                    ++_cacheDeferred;
                    continue;
                }
                _owed.erase(v.prop);
                v.prop->Paste(*v.value);
            }
            catch (Base::Exception& e) {
                FC_WARN(getFullName() << ": frame " << index << " not put back, "
                                      << v.prop->getFullName() << ": " << e.what());
                dropFrame(index);
                return false;
            }
        }
    }
    for (auto obj : frame.clean) {
        obj->purgeTouched();
    }
    frame.used = ++_cacheTick;
    ++_cacheReplayed;
    trimCache();
    // The document now shares this frame's values with the cache, and
    // gave up the ones it had: the next frame kept grows the heap by
    // itself only if those are still held, which is not known
    _cacheHeapMark = 0;
    return true;
}

void Animation::dropFrame(long index)
{
    auto it = _frames.find(index);
    if (it == _frames.end()) {
        return;
    }
    Frame& frame = *it->second;
    if (!frame.spilled) {
        _cacheBytes -= std::min(_cacheBytes, frame.bytes);
    }
    if (!frame.file.empty()) {
        _cacheDiskBytes -= std::min(_cacheDiskBytes, frame.fileBytes);
        Base::FileInfo(framePath(frame)).deleteFile();
    }
    _frames.erase(it);
}

std::string Animation::cacheDir() const
{
    auto doc = getDocument();
    if (!doc || !getNameInDocument()) {
        return {};
    }
    std::string dir = doc->TransientDir.getValue();
    if (dir.empty()) {
        return {};
    }
    dir += "/AnimationCache";
    Base::FileInfo top(dir);
    if (!top.exists() && !top.createDirectory()) {
        return {};
    }
    dir += "/";
    dir += getNameInDocument();
    Base::FileInfo own(dir);
    if (!own.exists() && !own.createDirectory()) {
        return {};
    }
    return dir;
}

bool Animation::spillFrame(long index, Frame& frame)
{
    // Out of memory, onto disk: each value as a save would write it
    // (App::captureValue, what the transaction log keeps a value as)
    if (frame.spilled) {
        return true;
    }
    if (frame.file.empty()) {
        std::string dir = cacheDir();
        auto doc = getDocument();
        if (dir.empty() || !doc) {
            return false;
        }
        double began = secondsNow();
        CaptureConfig config(*doc);
        config.blobs = nullptr;  // whole, in the frame's own file
        // Binary: a third smaller than the text a save writes, and quicker
        // read back (docs/Animation.md sec 4.1)
        config.preferBinary = true;
        std::string leaf = std::to_string(index) + ".frame";
        std::string name = dir + "/" + leaf;
        std::ofstream out(name, std::ios::binary | std::ios::trunc);
        if (!out) {
            return false;
        }
        putSize(out, frame.values.size());
        for (auto& v : frame.values) {
            CapturedValue value = captureValue(config, *v.value);
            if (!value.ok || !value.blobs.empty()) {
                out.close();
                Base::FileInfo(name).deleteFile();
                return false;
            }
            putBytes(out, value.fragment);
            putSize(out, value.attachments.size());
            for (auto& a : value.attachments) {
                putBytes(out, a.name);
                putBytes(out, a.bytes);
            }
        }
        out.flush();
        if (!out) {
            out.close();
            Base::FileInfo(name).deleteFile();
            return false;
        }
        frame.fileBytes = static_cast<std::size_t>(out.tellp());
        out.close();
        frame.file = leaf;
        _cacheDiskBytes += frame.fileBytes;
        _cacheDiskSeconds += secondsNow() - began;
        _cacheDiskWork += frame.bytes;
    }
    for (auto& v : frame.values) {
        v.value.reset();
    }
    frame.spilled = true;
    _cacheBytes -= std::min(_cacheBytes, frame.bytes);
    ++_cacheSpilled;
    return true;
}

bool Animation::loadFrame(Frame& frame)
{
    double began = secondsNow();
    std::ifstream in(framePath(frame), std::ios::binary);
    if (!in) {
        return false;
    }
    const std::uint64_t most = frame.fileBytes;
    if (frame.offset) {
        in.seekg(static_cast<std::streamoff>(frame.offset));
    }
    std::uint64_t count = 0;
    if (!getSize(in, count) || count != frame.values.size()) {
        return false;
    }
    std::vector<CapturedValue> values(count);
    for (auto& value : values) {
        std::uint64_t attachments = 0;
        if (!getBytes(in, value.fragment, most) || !getSize(in, attachments)
            || attachments > most) {
            return false;
        }
        value.attachments.resize(attachments);
        for (auto& a : value.attachments) {
            if (!getBytes(in, a.name, most) || !getBytes(in, a.bytes, most)) {
                return false;
            }
        }
        value.ok = true;
    }
    in.close();
    std::size_t deferred = 0;
    try {
        // A worker's frame names its strings in the worker's table. Given
        // from ids this file's table leased the worker, they come in under
        // those ids, the values read as they are; refused -- a string this
        // table came to hold under another id meanwhile -- each is taken in
        // by content as it is read (docs/WorkerProcess.md sec 15)
        std::unique_ptr<RestoreStrings> strings;
        if (frame.table) {
            auto hasher = getDocument()->getStringHasher();
            std::string why;
            if (frame.byId && hasher && hasher->takeRows(frame.rows, &why)) {
                ++_cacheById;
            }
            else {
                if (frame.byId) {
                    FC_LOG(getFullName() << ": a worker's frame read by content: " << why);
                }
                ++_cacheByContent;
                strings = std::make_unique<RestoreStrings>(frame.table, hasher);
            }
        }
        RestoreBatch batch;
        for (std::size_t i = 0; i < values.size(); ++i) {
            auto& v = frame.values[i];
            if (defers(*v.prop)) {
                // Not read: kept as it came, for settle()
                auto owed = std::make_unique<Owed>();
                owed->obj = v.obj;
                owed->captured = std::move(values[i]);
                if (strings) {
                    owed->table = frame.table;
                }
                _owed[v.prop] = std::move(owed);
                ++_cacheDeferred;
                ++deferred;
                continue;
            }
            _owed.erase(v.prop);
            restoreValue(*v.prop, values[i]);
        }
        batch.finish();
    }
    catch (Base::Exception& e) {
        FC_WARN(getFullName() << ": " << e.what());
        return false;
    }
    if (deferred) {
        // The document has not all of it: the frame stays on disk only
        _cacheDiskSeconds += secondsNow() - began;
        ++_cacheLoaded;
        return true;
    }
    // In memory again, as the document has it now; the file stays good
    std::size_t counted = 0;
    for (auto& v : frame.values) {
        v.value.reset(v.prop->Copy());
        if (!v.value) {
            return false;
        }
        counted += v.value->getMemSize();
    }
    if (!frame.bytes) {
        // Never in memory before, so never measured: as the frames that
        // were, or by its properties' own count
        frame.bytes = _cacheMeasuredFrames ? std::max(counted, _cacheMeasured / _cacheMeasuredFrames)
                                           : counted;
    }
    frame.spilled = false;
    _cacheBytes += frame.bytes;
    _cacheDiskSeconds += secondsNow() - began;
    _cacheDiskWork += frame.bytes;
    ++_cacheLoaded;
    return true;
}

void Animation::storeFrame(long index, Capture& capture, double cost)
{
    dropFrame(index);
    auto frame = std::make_unique<Frame>();
    frame->cost = cost;
    for (auto& [obj, prop] : capture.written) {
        if (!obj->isAttachedToDocument() || obj->isError()) {
            return;  // not a frame to show again without saying why
        }
        std::unique_ptr<Property> copy(prop->Copy());
        if (!copy) {
            return;
        }
        frame->bytes += copy->getMemSize();
        frame->values.push_back({obj, prop, std::move(copy)});
        capture.scope.insert(obj);
    }
    for (auto obj : capture.scope) {
        if (!obj->isAttachedToDocument()) {
            return;
        }
        if (obj->isError()) {
            return;
        }
        if (!obj->isTouched()) {
            frame->clean.push_back(obj);
        }
    }
    frame->scope = std::move(capture.scope);
    frame->used = ++_cacheTick;
    // What it holds, measured: the heap now against the heap when the
    // frame before was kept. Between the two the document gave up that
    // frame's values, which the cache holds on to, for this one's --
    // growth by one frame, the meshes the views made of it included.
    // Told only when nothing else moved the cache in between; otherwise
    // the mean of the frames measured so far, and a frame kept before
    // any was measured is put right once one is.
    static const auto group = GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/Animation");
    const bool measure = group->GetBool("CacheMeasure", true);
    std::size_t heap = measure ? heapInUse() : 0;
    if (heap && _cacheHeapMark && heap > _cacheHeapMark && !frame->values.empty()) {
        frame->bytes = std::max(frame->bytes, heap - _cacheHeapMark);
        frame->measured = true;
        _cacheMeasured += frame->bytes;
        if (++_cacheMeasuredFrames == 1) {
            for (auto& [i, other] : _frames) {
                if (!other->measured && !other->spilled && !other->values.empty()
                    && other->bytes < frame->bytes) {
                    _cacheBytes += frame->bytes - other->bytes;
                    other->bytes = frame->bytes;
                }
            }
        }
    }
    else if (_cacheMeasuredFrames && !frame->values.empty()) {
        frame->bytes = std::max(frame->bytes, _cacheMeasured / _cacheMeasuredFrames);
    }
    _cacheBytes += frame->bytes;
    _frames[index] = std::move(frame);
    ++_cacheStored;
    trimCache();
    _cacheHeapMark = measure ? heapInUse() : 0;
}

void Animation::trimCache()
{
    // Two budgets (docs/Animation.md sec 4): what memory may hold, and
    // what disk may. Over the first the frames shown longest ago go to
    // disk -- or are dropped, where recomputing one is quicker than
    // reading it back, or there is no disk to go to; over the second the
    // ones longest ago on disk are dropped. The frame on show stays.
    const std::size_t mb = 1024 * 1024;
    std::size_t memory = static_cast<std::size_t>(std::max(1L, cacheLimit("CacheLimitMB", 512))) * mb;
    std::size_t disk = static_cast<std::size_t>(std::max(0L, cacheLimit("CacheDiskLimitMB", 4096))) * mb;
    // In bytes, for a test: frames small enough to make by the hundred
    if (long bytes = cacheLimit("CacheLimitBytes", 0); bytes > 0) {
        memory = static_cast<std::size_t>(bytes);
    }
    if (long bytes = cacheLimit("CacheDiskLimitBytes", -1); bytes >= 0) {
        disk = static_cast<std::size_t>(bytes);
    }
    auto oldest = [this](bool spilled) {
        long found = -1;
        std::uint64_t used = _cacheTick;  // never the newest
        for (auto& [index, frame] : _frames) {
            if (frame->spilled == spilled && frame->used < used) {
                used = frame->used;
                found = index;
            }
        }
        return found;
    };
    while (_cacheBytes > memory) {
        long index = oldest(false);
        if (index < 0) {
            break;
        }
        Frame& frame = *_frames[index];
        // What the disk has cost so far, a byte: is this one worth it?
        static const auto group = GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/Animation");
        double trip = _cacheDiskWork > 0 && !group->GetBool("CacheDiskAlways", false)
            ? _cacheDiskSeconds / static_cast<double>(_cacheDiskWork)
                  * static_cast<double>(frame.bytes)
            : 0.0;
        if (disk == 0 || (frame.file.empty() && frame.cost < trip) || !spillFrame(index, frame)) {
            dropFrame(index);
        }
    }
    while (_cacheDiskBytes > disk) {
        long index = oldest(true);
        if (index < 0) {
            // Only files of frames also in memory are left: those go
            for (auto& [i, frame] : _frames) {
                if (!frame->file.empty() && frame->used < _cacheTick) {
                    _cacheDiskBytes -= std::min(_cacheDiskBytes, frame->fileBytes);
                    Base::FileInfo(framePath(*frame)).deleteFile();
                    frame->file.clear();
                    frame->fileBytes = 0;
                    if (_cacheDiskBytes <= disk) {
                        break;
                    }
                }
            }
            break;
        }
        dropFrame(index);
    }
}

void Animation::dropFramesReaching(const DocumentObject& obj, const Property& prop)
{
    // obj, and every object whose result depends on it, through any link,
    // an expression's hidden ones included; of a change of what the view
    // shows, only what reads it (docs/WorkerProcess.md sec 17)
    std::set<DocumentObject*> reached = writeReaches(obj, prop);
    reached.erase(this);
    if (reached.empty()) {
        return;
    }
    // The workers' copy is not the design any more; the pool sees that
    // itself, moves them to the next one (docs/WorkerProcess.md sec 4) and
    // drops the jobs the edit reaches. A frame made and not taken in yet
    // goes with them; the others stand
    if (_workers && (_workers->running() || !_workers->arrived.empty())
        && _workers->reaches(reached)) {
        stopWorkers("the design changed");
    }
    std::vector<long> gone;
    for (auto& [index, frame] : _frames) {
        for (auto o : frame->scope) {
            if (reached.count(o)) {
                gone.push_back(index);
                break;
            }
        }
    }
    for (long index : gone) {
        dropFrame(index);
    }
}

void Animation::clearCache()
{
    stopWorkers("the cache was cleared");
    if (_workers) {
        _workers->loaded.clear();
    }
    for (auto& [index, frame] : _frames) {
        if (!frame->file.empty()) {
            Base::FileInfo(framePath(*frame)).deleteFile();
        }
    }
    _frames.clear();
    _cacheBytes = 0;
    _cacheDiskBytes = 0;
    _cacheHeapMark = 0;
}

Animation::CacheInfo Animation::cacheInfo() const
{
    CacheInfo info;
    double rate = FrameRate.getValue();
    for (auto& v : _frames) {
        double t = Start.getValue() + static_cast<double>(v.first) / std::max(1e-9, rate);
        info.times.push_back(t);
        if (v.second->spilled) {
            info.onDisk.push_back(t);
        }
    }
    info.bytes = _cacheBytes;
    info.diskBytes = _cacheDiskBytes;
    info.stored = _cacheStored;
    info.replayed = _cacheReplayed;
    info.spilled = _cacheSpilled;
    info.loaded = _cacheLoaded;
    info.prepared = _cachePrepared;
    info.byId = _cacheById;
    info.byContent = _cacheByContent;
    info.deferred = _cacheDeferred;
    info.settled = _cacheSettled;
    info.owed = _owed.size();
    return info;
}

namespace
{
/// The start of a frame a worker wrote (docs/Animation.md sec 4.2): then its
/// table's hash, the seconds its recompute took, the property of each
/// value by its object's and its own name, the frame's scope and the clean
/// part of it by name, the strings its values name (a count plus one, then
/// the rows; 0 for none sent, docs/WorkerProcess.md sec 15) -- and from
/// there on what spillFrame() writes
const char WorkerFrameMagic[8] = {'F', 'C', 'A', 'W', 'F', 'R', '0', '2'};

void putName(std::ostream& out, const char* name)
{
    putBytes(out, name ? std::string(name) : std::string());
}
}  // namespace

double Animation::meanFrameCost() const
{
    double total = 0;
    long count = 0;
    // Not a frame whose recompute wrote nothing: the design at rest, say,
    // which says nothing of what the others cost
    for (auto& [index, frame] : _frames) {
        if (frame->cost > 0 && !frame->values.empty()) {
            total += frame->cost;
            ++count;
        }
    }
    return count ? total / static_cast<double>(count) : 0.0;
}

std::function<std::string(const DocumentObject&)> Animation::displayHint;
std::function<bool(const DocumentObject&)> Animation::drawnHere;

bool Animation::defers(const Property& prop) const
{
    // Geometry only: a number, a placement, is put back as it is, and
    // costs nothing to; a shape costs its parse, its element map, the
    // references to it, its appearance (docs/WorkerProcess.md sec 16)
    if (!_showing || !drawnHere || !prop.isDerivedFrom<PropertyComplexGeoData>()) {
        return false;
    }
    auto obj = freecad_cast<DocumentObject*>(prop.getContainer());
    return obj && obj != this && !drawnHere(*obj);
}

void Animation::showAt(double t)
{
    Base::FlagToggler<bool> showing(_showing, false);
    if (std::fabs(Time.getValue() - t) > TimeEpsilon) {
        Time.setValue(t);
    }
    else {
        activate();
    }
}

void Animation::settle()
{
    auto doc = getDocument();
    if (_owed.empty() || _settling || !doc) {
        return;
    }
    Base::FlagToggler<bool> flag(_settling, false);
    WriteScope animated(WriteCause::Animation);
    auto owed = std::move(_owed);
    _owed.clear();
    std::vector<DocumentObject*> clean;
    for (auto& [prop, o] : owed) {
        if (!o->obj || !o->obj->isAttachedToDocument()) {
            continue;
        }
        // As the frame left it: touched by the put back only
        if (!o->obj->isTouched()) {
            clean.push_back(o->obj);
        }
        try {
            if (o->value) {
                prop->Paste(*o->value);
            }
            else {
                std::unique_ptr<RestoreStrings> strings;
                if (o->table) {
                    strings = std::make_unique<RestoreStrings>(o->table, doc->getStringHasher());
                }
                RestoreBatch batch;
                restoreValue(*prop, o->captured);
                batch.finish();
            }
            ++_cacheSettled;
        }
        catch (Base::Exception& e) {
            // Left as it was: a recompute puts it right
            FC_WARN(getFullName() << ": " << prop->getFullName() << " not put in: " << e.what());
            o->obj->touch();
            clean.erase(std::remove(clean.begin(), clean.end(), o->obj), clean.end());
        }
    }
    for (auto obj : clean) {
        if (obj->isAttachedToDocument()) {
            obj->purgeTouched();
        }
    }
}
std::function<bool(const Property&, const std::string&, const CaptureConfig&, CapturedValue&)>
    Animation::captureForDisplay;

Animation::FrameWritten Animation::writeFrame(long index, const std::string& file,
                                              const std::string& tables,
                                              const std::map<std::string, std::string>& display)
{
    auto doc = getDocument();
    if (!doc || !getNameInDocument()) {
        THROWM(Base::RuntimeError, "The animation is not in a document");
    }
    const double rate = FrameRate.getValue();
    if (rate <= 0) {
        THROWM(Base::ValueError, "The animation has no frame rate");
    }
    if (Recompute.getValue() == RecomputeNever) {
        THROWM(Base::ValueError, "The animation recomputes nothing");
    }
    if (!Active.getValue()) {
        Active.setValue(true);  // evaluates, at Time
    }
    FrameOut out;
    out.index = index;
    out.file = file;
    out.tables = tables;
    out.display = display;
    _frameOut = &out;
    try {
        // A Time already there is no change, and evaluates nothing: written
        // again, the tracks touch what they write as a change of Time does
        const double t = Start.getValue() + static_cast<double>(index) / rate;
        if (std::fabs(Time.getValue() - t) <= TimeEpsilon) {
            evaluate();
        }
        else {
            Time.setValue(t);
        }
    }
    catch (...) {
        _frameOut = nullptr;
        throw;
    }
    _frameOut = nullptr;
    out.written.resident = WorkerPool::residentBytes();
    if (!out.done) {
        FC_THROWM(Base::RuntimeError,
                  "Frame " << index << " not made: "
                           << (out.error.empty() ? std::string("nothing was evaluated")
                                                 : out.error));
    }
    return out.written;
}

void Animation::writeFrameFile(FrameOut& out, Capture& capture, double cost)
{
    auto doc = getDocument();
    // What storeFrame() keeps, so what the cache that takes it in would
    for (auto& [obj, prop] : capture.written) {
        if (!obj->isAttachedToDocument() || obj->isError()) {
            out.error = std::string(obj->getFullName()) + " is in error";
            return;
        }
        capture.scope.insert(obj);
    }
    std::vector<DocumentObject*> clean;
    for (auto obj : capture.scope) {
        if (!obj->isAttachedToDocument() || obj->isError()) {
            out.error = std::string(obj->getFullName()) + " is in error";
            return;
        }
        if (!obj->isTouched()) {
            clean.push_back(obj);
        }
    }
    auto writeAtomic = [&out](const std::string& name, const std::function<bool(std::ostream&)>& body) {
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
            out.error = "cannot write " + name;
            return false;
        }
        return true;
    };
    // The string table the element maps name their strings in, once for
    // as long as it stays the same
    std::string hash;
    if (auto hasher = doc->getStringHasher()) {
        hash = hasher->contentHash();
        std::string name = out.tables + "/" + hash + ".table";
        if (!Base::FileInfo(name).exists()) {
            std::string bytes = hasher->saveTable();
            if (!writeAtomic(name, [&bytes](std::ostream& s) {
                    s.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
                    return bool(s);
                })) {
                if (out.error.empty()) {
                    out.error = "cannot write " + name;
                }
                return;
            }
        }
    }
    CaptureConfig config(*doc);
    config.blobs = nullptr;  // whole, in the frame's own file
    config.preferBinary = true;
    std::vector<CapturedValue> values;
    values.reserve(capture.written.size());
    std::vector<long> ids;
    for (auto& [obj, prop] : capture.written) {
        // Meshed as the view that shows the frame meshes it, the mesh kept
        // with the value (docs/WorkerProcess.md sec 14)
        CapturedValue value;
        auto hint = out.display.find(obj->getNameInDocument());
        if (hint == out.display.end() || !captureForDisplay
            || !captureForDisplay(*prop, hint->second, config, value)) {
            value = captureValue(config, *prop);
        }
        if (!value.ok || !value.blobs.empty()) {
            out.error = std::string(prop->getFullName()) + " cannot be written";
            return;
        }
        ids.insert(ids.end(), value.stringIds.begin(), value.stringIds.end());
        values.push_back(std::move(value));
    }
    // The strings the values name, under their ids: given from ids the
    // pool's table leased this worker, so the cache takes them in as they
    // are (docs/WorkerProcess.md sec 15). None without a lease
    auto hasher = doc->getStringHasher();
    const bool byId = hasher && hasher->lease();
    std::vector<StringHasher::Row> rows;
    if (byId) {
        rows = hasher->rowsOf(ids);
    }
    std::size_t bytes = 0;
    bool ok = writeAtomic(out.file, [&](std::ostream& s) {
        s.write(WorkerFrameMagic, sizeof(WorkerFrameMagic));
        putBytes(s, hash);
        std::uint64_t bits = 0;
        static_assert(sizeof(bits) == sizeof(cost));
        std::memcpy(&bits, &cost, sizeof(bits));
        putSize(s, bits);
        putSize(s, capture.written.size());
        for (auto& [obj, prop] : capture.written) {
            putName(s, obj->getNameInDocument());
            putName(s, prop->getName());
        }
        putSize(s, capture.scope.size());
        for (auto obj : capture.scope) {
            putName(s, obj->getNameInDocument());
        }
        putSize(s, clean.size());
        for (auto obj : clean) {
            putName(s, obj->getNameInDocument());
        }
        putSize(s, byId ? rows.size() + 1 : 0);
        if (byId) {
            StringHasher::writeRows(s, rows);
        }
        putSize(s, values.size());
        for (auto& value : values) {
            putBytes(s, value.fragment);
            putSize(s, value.attachments.size());
            for (auto& a : value.attachments) {
                putBytes(s, a.name);
                putBytes(s, a.bytes);
            }
        }
        bytes = static_cast<std::size_t>(s.tellp());
        return bool(s);
    });
    if (!ok) {
        if (out.error.empty()) {
            out.error = "cannot write " + out.file;
        }
        return;
    }
    out.written.bytes = bytes;
    out.written.cost = cost;
    out.written.table = hash;
    out.done = true;
}

bool Animation::adoptFrame(long index, const std::string& file)
{
    Base::FileInfo info(file);
    auto discard = [&info]() {
        info.deleteFile();
        return false;
    };
    auto doc = getDocument();
    if (!doc || !_workers || _frames.count(index)) {
        return discard();  // made here meanwhile
    }
    std::ifstream in(file, std::ios::binary);
    if (!in) {
        return false;
    }
    const std::uint64_t most = info.size();
    char magic[sizeof(WorkerFrameMagic)];
    in.read(magic, sizeof(magic));
    if (!in || std::memcmp(magic, WorkerFrameMagic, sizeof(magic)) != 0) {
        return discard();
    }
    std::string hash;
    std::uint64_t bits = 0;
    if (!getBytes(in, hash, most) || !getSize(in, bits)) {
        return discard();
    }
    auto frame = std::make_unique<Frame>();
    std::memcpy(&frame->cost, &bits, sizeof(bits));
    std::string name;
    std::string propName;
    std::uint64_t count = 0;
    if (!getSize(in, count) || count > most) {
        return discard();
    }
    for (std::uint64_t i = 0; i < count; ++i) {
        if (!getBytes(in, name, most) || !getBytes(in, propName, most)) {
            return discard();
        }
        auto obj = doc->getObject(name.c_str());
        auto prop = obj ? obj->getPropertyByName(propName.c_str()) : nullptr;
        if (!prop) {
            FC_WARN(getFullName() << ": frame " << index << " from a worker names "
                                  << name << "." << propName << ", which is not here");
            return discard();
        }
        frame->values.push_back({obj, prop, nullptr});
    }
    auto readObjects = [&](auto&& take) {
        std::uint64_t n = 0;
        if (!getSize(in, n) || n > most) {
            return false;
        }
        for (std::uint64_t i = 0; i < n; ++i) {
            if (!getBytes(in, name, most)) {
                return false;
            }
            auto obj = doc->getObject(name.c_str());
            if (!obj) {
                return false;
            }
            take(obj);
        }
        return true;
    };
    if (!readObjects([&](DocumentObject* obj) { frame->scope.insert(obj); })
        || !readObjects([&](DocumentObject* obj) { frame->clean.push_back(obj); })) {
        return discard();
    }
    std::uint64_t rows = 0;
    if (!getSize(in, rows) || rows > most) {
        return discard();
    }
    if (rows) {
        frame->byId = true;
        if (!StringHasher::readRows(in, frame->rows, most) || frame->rows.size() != rows - 1) {
            return discard();
        }
    }
    frame->offset = static_cast<std::uint64_t>(in.tellg());
    in.close();
    if (!hash.empty()) {
        frame->table = _workers->table(hash);
        if (!frame->table) {
            return discard();
        }
    }
    frame->file = info.fileName();
    frame->fileBytes = static_cast<std::size_t>(most);
    frame->spilled = true;
    // As new as the frame on show, which trimming never lets go of
    frame->used = _cacheTick;
    _cacheDiskBytes += frame->fileBytes;
    _frames[index] = std::move(frame);
    ++_cachePrepared;
    trimCache();
    return true;
}

void Animation::activate()
{
    if (!Active.getValue()) {
        Active.setValue(true);  // evaluates
    }
    else {
        evaluate();
    }
}

void Animation::deactivate(bool recompute)
{
    auto doc = getDocument();
    _pending = false;
    if (!_owed.empty()) {
        if (recompute && doc && Recompute.getValue() != RecomputeNever
            && !doc->testStatus(Document::Recomputing)) {
            // What was held back is recomputed from the rest values below,
            // not put in to be replaced at once
            auto owed = std::move(_owed);
            _owed.clear();
            for (auto& [prop, o] : owed) {
                if (o->obj && o->obj->isAttachedToDocument()) {
                    o->obj->touch();
                }
            }
        }
        else {
            settle();
        }
    }
    // A handler's tracks keep their own rest: a camera put back. Those of
    // the Animations played as strips too, which wrote as this one, as
    // evaluate() plays them
    std::function<void(const Animation*, int)> putBack = [&](const Animation* owner, int depth) {
        for (auto& track : owner->Tracks.getValues()) {
            if (track.kind == "Strip") {
                auto child = doc ? doc->getObject(track.strip.child.c_str()) : nullptr;
                if (depth < 8 && child && child != this
                    && child->isDerivedFrom(Animation::getClassTypeId())) {
                    putBack(static_cast<const Animation*>(child), depth + 1);
                }
            }
            else if (track.kind != "Property") {
                if (auto handler = AnimationTrackHandler::get(track.kind)) {
                    try {
                        handler->deactivate(*this, track);
                    }
                    catch (Base::Exception& e) {
                        e.ReportException();
                    }
                }
            }
        }
    };
    putBack(this, 0);
    if (_rest.empty()) {
        return;
    }
    std::vector<DocumentObject*> purge;
    {
        WriteScope animated(WriteCause::Animation);
        auto rest = std::move(_rest);
        _rest.clear();
        auto& owners = restOwners();
        for (auto& [prop, r] : rest) {
            owners.erase(prop);
            // Put back only a pose of ours; a value somebody wrote since is
            // the design's
            if (!r->obj || !r->obj->isAttachedToDocument() || !r->rest || !r->written
                || !r->written->isSame(*prop)) {
                continue;
            }
            try {
                const_cast<Property*>(prop)->Paste(*r->rest);
            }
            catch (Base::Exception& e) {
                FC_ERR(getFullName() << ": cannot restore " << prop->getFullName() << ": "
                                     << e.what());
            }
            if (!r->touched) {
                purge.push_back(r->obj);
            }
        }
        if (!recompute || !doc || doc->testStatus(Document::Recomputing)) {
            return;
        }
        if (Recompute.getValue() == RecomputeNever) {
            // Never recomputed while playing, so nothing derived holds the
            // pose: what the writes touched is as it was
            for (auto obj : purge) {
                if (obj->isAttachedToDocument()) {
                    obj->purgeTouched();
                }
            }
        }
        else {
            doc->recompute();
        }
    }
}

double Animation::endTime() const
{
    double end = End.getValue();
    if (end > 0) {
        return end;
    }
    for (auto& t : Tracks.getValues()) {
        if (!t.keys.empty()) {
            end = std::max(end, t.keys.back().key.t);
        }
    }
    for (auto& span : stripSpans()) {
        end = std::max(end, span.end);
    }
    return end;
}

std::vector<double> Animation::frames() const
{
    std::vector<double> res;
    double rate = FrameRate.getValue();
    if (rate <= 0) {
        return res;
    }
    double start = Start.getValue();
    double end = endTime();
    for (long i = 0;; ++i) {
        double t = start + static_cast<double>(i) / rate;
        if (t > end + TimeEpsilon) {
            break;
        }
        res.push_back(t);
    }
    return res;
}

Py::Object Animation::value(int trackId, double t) const
{
    auto track = Tracks.getTrack(trackId);
    if (!track) {
        FC_THROWM(Base::IndexError, "no animation track " << trackId);
    }
    if (track->keys.empty()) {
        return Py::None();
    }
    if (track->kind != "Property") {
        Curve curve;
        track->makeCurve(curve);
        std::vector<double> nums;
        if (!curve.evaluate(t, nums)) {
            return Py::None();
        }
        Py::Tuple res(nums.size());
        for (std::size_t i = 0; i < nums.size(); ++i) {
            res.setItem(i, Py::Float(nums[i]));
        }
        return res;
    }
    Target target;
    bool resolved = resolve(*track, target);
    std::unique_ptr<Property> temp;
    if (track->depth() == 0 || (resolved && target.depth == 0)) {
        if (resolved) {
            temp.reset(target.prop->Copy());
        }
        else {
            temp = makeProperty(track->valueType, track->unit);
        }
    }
    else {
        temp = makeProperty(track->valueType, track->unit);
    }
    if (!temp) {
        return Py::None();
    }
    if (track->stepped()) {
        auto it = std::upper_bound(
            track->keys.begin(), track->keys.end(), t + TimeEpsilon,
            [](double v, const AnimationKey& k) { return v < k.key.t; });
        const auto& key = it == track->keys.begin() ? *it : *(it - 1);
        restoreText(*temp, key.text);
    }
    else {
        Curve curve;
        track->makeCurve(curve);
        std::vector<double> nums;
        if (!curve.evaluate(t, nums) || !temp->setAnimValue(track->layout, nums)) {
            return Py::None();
        }
    }
    return Py::asObject(temp->getPyObject());
}

void Animation::connectDocument()
{
    _conns.clear();
    auto doc = getDocument();
    if (!doc) {
        return;
    }
    _conns.emplace_back(doc->signalStartSave.connect([this](const Document&, const std::string&) {
        // A save writes the design: the rest values, and what they
        // recompute to (docs/Animation.md 3.8)
        if (Active.getValue() && !_rest.empty()) {
            _saving = true;
            deactivate(true);
        }
        settle();
        // A frame on disk names its element maps' strings by the ids the
        // file's table has now, and a save may give that table up
        std::vector<long> gone;
        for (auto& [index, frame] : _frames) {
            if (frame->offset) {
                continue;  // a worker's, naming strings of its own table
            }
            if (frame->spilled) {
                gone.push_back(index);
            }
            else if (!frame->file.empty()) {
                _cacheDiskBytes -= std::min(_cacheDiskBytes, frame->fileBytes);
                Base::FileInfo(framePath(*frame)).deleteFile();
                frame->file.clear();
                frame->fileBytes = 0;
            }
        }
        for (long index : gone) {
            dropFrame(index);
        }
    }));
    _conns.emplace_back(doc->signalFinishSave.connect([this](const Document&, const std::string&) {
        if (_saving) {
            _saving = false;
            evaluate();
        }
    }));
    auto pending = [this](const Document&) {
        if (_pending) {
            evaluate();
        }
    };
    _conns.emplace_back(doc->signalUndo.connect(pending));
    _conns.emplace_back(doc->signalRedo.connect(pending));
    _conns.emplace_back(doc->signalNewObject.connect([this](const DocumentObject&) {
        clearCache();
    }));
    _conns.emplace_back(doc->signalRecomputedObject.connect([this](const DocumentObject& obj) {
        if (_capture) {
            _capture->scope.insert(const_cast<DocumentObject*>(&obj));
        }
    }));
    _conns.emplace_back(doc->signalBeforeRecompute.connect([this](const Document&) {
        // A recompute reads what showAt() held back
        settle();
    }));
    _conns.emplace_back(doc->signalDeletedObject.connect([this](const DocumentObject& obj) {
        clearCache();
        for (auto it = _owed.begin(); it != _owed.end();) {
            it = it->second->obj == &obj ? _owed.erase(it) : std::next(it);
        }
        if (&obj == this) {
            return;
        }
        // Kept by the undo as it is now: put the design back in it first
        WriteScope animated(WriteCause::Animation);
        for (auto& [prop, r] : _rest) {
            if (r->obj == &obj && r->rest && r->written && r->written->isSame(*prop)) {
                try {
                    const_cast<Property*>(prop)->Paste(*r->rest);
                }
                catch (Base::Exception& e) {
                    e.ReportException();
                }
            }
        }
        dropRest(&obj, nullptr);
    }));
    _conns.emplace_back(doc->signalBeforeChangeObject.connect(
        [this](const DocumentObject& obj, const Property& prop) {
            if (!_owed.empty() && &obj != this
                && !(WriteScope::causes() & WriteCause::Animation)) {
                // An edit, an undo: of a document as it is at Time
                settle();
            }
            onBeforeRecord(obj, prop);
        }));
    _conns.emplace_back(doc->signalChangedObject.connect(
        [this](const DocumentObject& obj, const Property& prop) {
            if (_capture) {
                // What the frame's recompute writes: kept once it is over
                if (&obj != this && _capture->seen.insert(&prop).second) {
                    _capture->written.emplace_back(const_cast<DocumentObject*>(&obj),
                                                   const_cast<Property*>(&prop));
                }
            }
            else if ((!_frames.empty() || _workers) && !(WriteScope::causes() & WriteCause::Animation)) {
                if (&obj != this) {
                    // The design changed: what a frame kept of it, or of
                    // anything that depends on it, is not what a
                    // recompute would give now
                    dropFramesReaching(obj, prop);
                }
                else if (&prop == &Tracks || &prop == &Start || &prop == &FrameRate
                         || &prop == &Recompute || &prop == &Cache) {
                    // What a frame is changed: nothing kept stands, nor
                    // the workers' copy, unless only Cache changed
                    if (&prop != &Cache) {
                        designChanged();
                    }
                    clearCache();
                }
            }
            onRecord(obj, prop);
        }));
    _conns.emplace_back(
        GetApplication().signalFinishRestoreDocument.connect([this](const Document& d) {
            if (&d == getDocument() && _pending) {
                evaluate();
            }
        }));
    _conns.emplace_back(GetApplication().signalRemoveDynamicProperty.connect(
        [this](const Property& prop) {
            clearCache();
            dropRest(nullptr, &prop);
            _owed.erase(const_cast<Property*>(&prop));
        }));
}

void Animation::onSettingDocument()
{
    DocumentObject::onSettingDocument();
    connectDocument();
}

void Animation::onChanged(const Property* prop)
{
    DocumentObject::onChanged(prop);
    if (prop == &Active || prop == &Cache || prop == &Recompute) {
        // Before the frame this change evaluates is built for display
        if (Active.getValue() && isCaching()) {
            cachers().insert(this);
        }
        else {
            cachers().erase(this);
            stopWorkers(Active.getValue() ? "the frames are not kept" : "the animation stopped");
        }
    }
    auto doc = getDocument();
    if (!doc || isRestoring() || doc->testStatus(Document::Restoring)) {
        return;
    }
    if (prop == &Time) {
        // Setting the time makes this the playing Animation
        if (!Active.getValue()) {
            Active.setValue(true);
        }
        else {
            evaluate();
        }
    }
    else if (prop == &Active) {
        if (Active.getValue()) {
            for (auto obj : doc->getObjectsOfType(Animation::getClassTypeId())) {
                auto other = static_cast<Animation*>(obj);
                if (other != this && other->Active.getValue()) {
                    other->Active.setValue(false);  // puts its rest values back
                }
            }
            evaluate();
        }
        else {
            deactivate(true);
        }
    }
    else if (prop == &Tracks) {
        // A key Record makes is of the value on show already
        if (Active.getValue() && !_recordingKey) {
            evaluate();
        }
    }
    else if (prop == &Recording) {
        if (Recording.getValue()) {
            recorders().insert(this);
        }
        else {
            recorders().erase(this);
        }
        viewChanging = nullptr;
        if (Recording.getValue() && !Active.getValue()) {
            Active.setValue(true);
        }
    }
}

void Animation::onDocumentRestored()
{
    DocumentObject::onDocumentRestored();
    // Evaluated once the document is whole (connectDocument()): a
    // recompute does not run in the middle of a restore
    if (Active.getValue()) {
        _pending = true;
    }
}

void Animation::unsetupObject()
{
    recorders().erase(this);
    cachers().erase(this);
    clearCache();
    // Deleted: the design is put back as it was
    deactivate(true);
    _conns.clear();
    DocumentObject::unsetupObject();
}

PyObject* Animation::getPyObject()
{
    if (PythonObject.is(Py::_None())) {
        PythonObject = Py::Object(new AnimationPy(this), true);
    }
    return Py::new_reference_to(PythonObject);
}
