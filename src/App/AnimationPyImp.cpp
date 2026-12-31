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

#include <array>

#include <Base/PyWrapParseTupleAndKeywords.h>
#include <Base/PyText.h>

#include "Animation.h"
#include "Document.h"
#include "DocumentObjectPy.h"

// inclusion of the generated files (generated out of AnimationPy.xml)
#include "AnimationPy.h"
#include "AnimationPy.cpp"

using namespace App;

namespace
{

/// An easing from a type name, or (type, mode[, amplitude, period, overshoot])
Anim::Easing easingOf(PyObject* obj)
{
    Anim::Easing e;
    if (PyUnicode_Check(obj)) {
        Anim::fromName(Base::pyUtf8(obj), e.type);
        return e;
    }
    Py::Sequence seq(obj);
    if (seq.size() < 1 || seq.size() > 5) {
        FC_THROWM(Base::TypeError, "easing: a name, or (type, mode[, amplitude, period, overshoot])");
    }
    Anim::fromName(Py::String(seq[0]).as_std_string().c_str(), e.type);
    if (seq.size() > 1) {
        Anim::fromName(Py::String(seq[1]).as_std_string().c_str(), e.mode);
    }
    if (seq.size() > 2) {
        e.amplitude = Py::Float(seq[2]);
    }
    if (seq.size() > 3) {
        e.period = Py::Float(seq[3]);
    }
    if (seq.size() > 4) {
        e.overshoot = Py::Float(seq[4]);
    }
    return e;
}

Py::Object easingTuple(const Anim::Easing& e)
{
    return Py::TupleN(Py::String(Anim::nameOf(e.type)), Py::String(Anim::nameOf(e.mode)),
                      Py::Float(e.amplitude), Py::Float(e.period), Py::Float(e.overshoot));
}

/// The track `path` names: a property's, or a handler's ("Camera",
/// "Camera:<view>") when the part before a colon is a handler's kind
int trackOfPath(Animation* anim, const char* path, bool create)
{
    std::string s(path);
    auto colon = s.find(':');
    std::string kind = s.substr(0, colon);
    if (kind == "Strip" && colon != std::string::npos) {
        std::string child = s.substr(colon + 1);
        for (auto& t : anim->Tracks.getValues()) {
            if (t.kind == "Strip" && t.strip.child == child) {
                return t.id;
            }
        }
        FC_THROWM(Base::ValueError, "no strip of " << child);
    }
    if (AnimationTrackHandler::get(kind)) {
        return anim->handlerTrackOf(kind, colon == std::string::npos ? std::string()
                                                                      : s.substr(colon + 1),
                                    create);
    }
    return anim->trackOf(anim->parsePath(s), create);
}

int keyIndex(const AnimationTrack& track, double t)
{
    int i = track.find(t);
    if (i < 0) {
        FC_THROWM(Base::IndexError, "no key at " << t << " s on " << track.pathString());
    }
    return i;
}

}  // namespace

std::string AnimationPy::representation() const
{
    return {"<Animation object>"};
}

PyObject* AnimationPy::addKey(PyObject* args, PyObject* kwds)
{
    const char* path;
    double t;
    PyObject* value = Py_None;
    const char* interp = nullptr;
    PyObject* easing = Py_None;
    const char* python = nullptr;
    static const std::array<const char*, 7> kwlist {"path",   "time",   "value", "interp",
                                                    "easing", "python", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwds, "sd|OzOz", kwlist, &path, &t, &value,
                                             &interp, &easing, &python)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        Anim::Interp i {};
        Anim::Easing e;
        bool hasEasing = easing != Py_None;
        if (hasEasing) {
            e = easingOf(easing);
            i = Anim::Interp::Easing;
        }
        if (python) {
            i = Anim::Interp::Python;
        }
        if (interp) {
            Anim::fromName(interp, i);
        }
        if (i == Anim::Interp::Python && (!python || !python[0])) {
            FC_THROWM(Base::ValueError, "a Python interpolation needs python, an expression in u");
        }
        int track = trackOfPath(anim, path, true);
        int id = anim->setKey(track, t, value, (interp || hasEasing || python) ? &i : nullptr,
                              hasEasing ? &e : nullptr);
        if (i == Anim::Interp::Python) {
            const std::string text(python);
            anim->Tracks.setInterp({{anim->Tracks.getTrack(track)->id, id}}, i, nullptr, &text);
        }
        return Py::new_reference_to(Py::Long(id));
    }
    PY_CATCH
}

PyObject* AnimationPy::removeKey(PyObject* args)
{
    const char* path;
    double t;
    if (!PyArg_ParseTuple(args, "sd", &path, &t)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto track = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        anim->Tracks.removeKey(track->id, track->keys[keyIndex(*track, t)].id);
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::moveKey(PyObject* args)
{
    const char* path;
    double t;
    double to;
    if (!PyArg_ParseTuple(args, "sdd", &path, &t, &to)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto track = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        int i = keyIndex(*track, t);
        anim->Tracks.moveKeys({{track->id, track->keys[i].id}}, to - track->keys[i].key.t);
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::setInterp(PyObject* args, PyObject* kwds)
{
    const char* path;
    double t;
    const char* interp;
    PyObject* easing = Py_None;
    const char* python = nullptr;
    static const std::array<const char*, 6> kwlist {"path",   "time",   "interp",
                                                    "easing", "python", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwds, "sds|Oz", kwlist, &path, &t, &interp,
                                             &easing, &python)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto track = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        Anim::Interp i;
        Anim::fromName(interp, i);
        if (i == Anim::Interp::Python && (!python || !python[0])) {
            FC_THROWM(Base::ValueError, "a Python interpolation needs python, an expression in u");
        }
        Anim::Easing e;
        if (easing != Py_None) {
            e = easingOf(easing);
        }
        const std::string text(python ? python : "");
        anim->Tracks.setInterp({{track->id, track->keys[keyIndex(*track, t)].id}}, i,
                               easing != Py_None ? &e : nullptr, python ? &text : nullptr);
        Py_Return;
    }
    PY_CATCH
}

namespace
{

Py::Tuple handleTuple(const Anim::Handle& h)
{
    Py::Tuple dv(h.dv.size());
    for (std::size_t i = 0; i < h.dv.size(); ++i) {
        dv.setItem(i, Py::Float(h.dv[i]));
    }
    return Py::TupleN(Py::String(Anim::nameOf(h.type)), Py::Float(h.dt), dv);
}

/// A side of setHandles(): \a now as the curve has it, changed by \a arg;
/// true when \a arg gave its values
bool handleOf(PyObject* arg, const Anim::Handle& now, std::size_t size, Anim::Handle& out)
{
    out = now;
    if (PyUnicode_Check(arg)) {
        Anim::fromName(Base::pyUtf8(arg), out.type);
        return false;
    }
    Py::Sequence seq(arg);
    if (seq.size() != 3) {
        FC_THROWM(Base::TypeError, "a handle is a type name or (type, dt, dv)");
    }
    Anim::fromName(Py::String(seq[0]).as_std_string("utf-8").c_str(), out.type);
    out.dt = Py::Float(seq[1]);
    Py::Object dv(seq[2]);
    out.dv.assign(size, 0.0);
    if (PyNumber_Check(dv.ptr())) {
        if (size != 1) {
            FC_THROWM(Base::ValueError, "the value has " << size << " numbers: give dv for each");
        }
        out.dv[0] = Py::Float(dv);
    }
    else {
        Py::Sequence nums(dv);
        if (static_cast<std::size_t>(nums.size()) != size) {
            FC_THROWM(Base::ValueError, "the value has " << size << " numbers, dv " << nums.size());
        }
        for (std::size_t i = 0; i < size; ++i) {
            out.dv[i] = Py::Float(nums[i]);
        }
    }
    return true;
}

}  // namespace

PyObject* AnimationPy::handles(PyObject* args)
{
    const char* path;
    double t;
    if (!PyArg_ParseTuple(args, "sd", &path, &t)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto track = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        const int i = keyIndex(*track, t);
        Anim::Curve curve;
        track->makeCurve(curve);
        const auto& k = curve.keys[i];
        return Py::new_reference_to(Py::TupleN(handleTuple(k.left), handleTuple(k.right)));
    }
    PY_CATCH
}

PyObject* AnimationPy::setHandles(PyObject* args, PyObject* kwds)
{
    const char* path;
    double t;
    PyObject* left = Py_None;
    PyObject* right = Py_None;
    static const std::array<const char*, 5> kwlist {"path", "time", "left", "right", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwds, "sd|OO", kwlist, &path, &t, &left,
                                             &right)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto track = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        if (track->stepped()) {
            FC_THROWM(Base::TypeError, track->pathString() << " is stepped: it has no handles");
        }
        const int i = keyIndex(*track, t);
        Anim::Curve curve;
        track->makeCurve(curve);
        const auto& now = curve.keys[i];
        const std::size_t size = now.v.size();
        Anim::Handle l = track->keys[i].key.left;
        Anim::Handle r = track->keys[i].key.right;
        bool lGiven = false;
        bool rGiven = false;
        if (left != Py_None) {
            lGiven = handleOf(left, now.left, size, l);
        }
        if (right != Py_None) {
            rGiven = handleOf(right, now.right, size, r);
        }
        // The side not given values turned onto the line of the one that
        // was: an Aligned one, or, left alone opposite an Aligned one given,
        // a computed one -- which would otherwise turn that one onto its
        // own line (Curve::prepare), as Blender makes both Aligned when one
        // handle of an Auto key is dragged
        using Anim::HandleType;
        auto computed = [](HandleType type) {
            return type == HandleType::AutoClamped || type == HandleType::Auto
                || type == HandleType::Vector;
        };
        auto follow = [&](const Anim::Handle& by, PyObject* arg, const Anim::Handle& was,
                          Anim::Handle& other) {
            if (other.type == HandleType::Aligned
                || (arg == Py_None && by.type == HandleType::Aligned && computed(other.type))) {
                other = was;
                other.type = HandleType::Aligned;
                Anim::alignHandle(by, other);
            }
        };
        if (lGiven && !rGiven) {
            follow(l, right, now.right, r);
        }
        else if (rGiven && !lGiven) {
            follow(r, left, now.left, l);
        }
        anim->Tracks.setHandles({track->id, track->keys[i].id}, l, r);
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::addTrack(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        return Py::new_reference_to(Py::Long(trackOfPath(anim, path, true)));
    }
    PY_CATCH
}

PyObject* AnimationPy::removeTrack(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        anim->Tracks.removeTrack(trackOfPath(anim, path, false));
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::track(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto t = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        Py::Dict d;
        d.setItem("Id", Py::Long(t->id));
        d.setItem("Kind", Py::String(t->kind));
        d.setItem("Path", Py::String(t->pathString()));
        d.setItem("ValueType", Py::String(t->valueType));
        d.setItem("Unit", Py::String(t->unit));
        d.setItem("Label", Py::String(t->label));
        d.setItem("Mute", Py::Boolean(t->mute));
        d.setItem("Lock", Py::Boolean(t->lock));
        d.setItem("Stepped", Py::Boolean(t->stepped()));
        d.setItem("Extrapolation", Py::TupleN(Py::String(Anim::nameOf(t->before)),
                                              Py::String(Anim::nameOf(t->after))));
        d.setItem("Rotation", Py::String(Anim::nameOf(t->rotation)));
        d.setItem("State", Py::String(App::toString(anim->state(t->id))));
        Py::List keys;
        for (auto& k : t->keys) {
            Py::Dict kd;
            kd.setItem("Id", Py::Long(k.id));
            kd.setItem("Time", Py::Float(k.key.t));
            kd.setItem("Interp", Py::String(Anim::nameOf(k.key.interp)));
            if (k.key.interp == Anim::Interp::Easing) {
                kd.setItem("Easing", easingTuple(k.key.easing));
            }
            if (k.key.interp == Anim::Interp::Python) {
                kd.setItem("Python", Py::String(k.key.python));
            }
            kd.setItem("Handles", Py::TupleN(Py::String(Anim::nameOf(k.key.left.type)),
                                             Py::String(Anim::nameOf(k.key.right.type))));
            if (t->stepped()) {
                kd.setItem("Text", Py::String(k.text));
            }
            else {
                Py::Tuple nums(k.key.v.size());
                for (std::size_t i = 0; i < k.key.v.size(); ++i) {
                    nums.setItem(i, Py::Float(k.key.v[i]));
                }
                kd.setItem("Numbers", nums);
            }
            keys.append(kd);
        }
        d.setItem("Keys", keys);
        return Py::new_reference_to(d);
    }
    PY_CATCH
}

PyObject* AnimationPy::setTrack(PyObject* args, PyObject* kwds)
{
    const char* path;
    const char* label = nullptr;
    PyObject* mute = Py_None;
    PyObject* lock = Py_None;
    PyObject* extrap = Py_None;
    const char* rotation = nullptr;
    static const std::array<const char*, 7> kwlist {"path", "label", "mute", "lock",
                                                    "extrapolation", "rotation", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwds, "s|zOOOz", kwlist, &path, &label, &mute,
                                             &lock, &extrap, &rotation)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        int id = trackOfPath(anim, path, false);
        if (rotation) {
            Anim::RotationMode mode;
            Anim::fromName(rotation, mode);
            anim->setRotationMode(id, mode);
        }
        AnimationTrack o = *anim->Tracks.getTrack(id);
        if (label) {
            o.label = label;
        }
        if (mute != Py_None) {
            o.mute = PyObject_IsTrue(mute) != 0;
        }
        if (lock != Py_None) {
            o.lock = PyObject_IsTrue(lock) != 0;
        }
        if (extrap != Py_None) {
            if (PyUnicode_Check(extrap)) {
                Anim::fromName(Base::pyUtf8(extrap), o.before);
                o.after = o.before;
            }
            else {
                Py::Sequence seq(extrap);
                if (seq.size() != 2) {
                    FC_THROWM(Base::TypeError, "extrapolation: a name, or (before, after)");
                }
                Anim::fromName(Py::String(seq[0]).as_std_string().c_str(), o.before);
                Anim::fromName(Py::String(seq[1]).as_std_string().c_str(), o.after);
            }
        }
        if (!(o == *anim->Tracks.getTrack(id))) {
            anim->Tracks.setTrackOptions(id, o);
        }
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::keys(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto t = anim->Tracks.getTrack(trackOfPath(anim, path, false));
        Py::List list;
        for (auto& k : t->keys) {
            list.append(Py::TupleN(Py::Float(k.key.t), anim->value(t->id, k.key.t),
                                   Py::String(Anim::nameOf(k.key.interp))));
        }
        return Py::new_reference_to(list);
    }
    PY_CATCH
}

PyObject* AnimationPy::value(PyObject* args)
{
    const char* path;
    double t;
    if (!PyArg_ParseTuple(args, "sd", &path, &t)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        int id = trackOfPath(anim, path, false);
        return Py::new_reference_to(anim->value(id, t));
    }
    PY_CATCH
}

PyObject* AnimationPy::state(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        int id = trackOfPath(anim, path, false);
        return Py::new_reference_to(Py::String(App::toString(anim->state(id))));
    }
    PY_CATCH
}

PyObject* AnimationPy::keyNow(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        std::string s(path);
        if (AnimationTrackHandler::get(s.substr(0, s.find(':')))) {
            int id = trackOfPath(anim, path, true);
            return Py::new_reference_to(Py::Long(anim->setKey(id, anim->Time.getValue())));
        }
        return Py::new_reference_to(Py::Long(anim->keyNow(anim->parsePath(path))));
    }
    PY_CATCH
}

PyObject* AnimationPy::keyState(PyObject* args)
{
    const char* path;
    if (!PyArg_ParseTuple(args, "s", &path)) {
        return nullptr;
    }
    PY_TRY
    {
        static const char* names[] = {"None", "Animated", "Keyed", "Changed"};
        auto anim = getAnimationPtr();
        auto state = anim->keyState(anim->parsePath(path));
        return Py::new_reference_to(Py::String(names[static_cast<int>(state)]));
    }
    PY_CATCH
}

PyObject* AnimationPy::nextKeyTime(PyObject* args)
{
    PyObject* forward = Py_True;
    if (!PyArg_ParseTuple(args, "|O", &forward)) {
        return nullptr;
    }
    PY_TRY
    {
        return Py::new_reference_to(
            Py::Float(getAnimationPtr()->nextKeyTime(PyObject_IsTrue(forward) != 0)));
    }
    PY_CATCH
}

namespace
{

/// The options of addStrip and setStrip, onto `strip`
void stripOptions(PyObject* kwds, AnimationStrip& strip)
{
    if (!kwds) {
        return;
    }
    Py::Dict d(kwds);
    for (auto it = d.begin(); it != d.end(); ++it) {
        std::string key = Py::String((*it).first).as_std_string();
        Py::Object v((*it).second);
        if (key == "start") {
            fromString(Py::String(v).as_std_string().c_str(), strip.start);
        }
        else if (key == "blend") {
            fromString(Py::String(v).as_std_string().c_str(), strip.blend);
        }
        else if (key == "offset") {
            strip.offset = Py::Float(v);
        }
        else if (key == "scale") {
            strip.scale = Py::Float(v);
            if (strip.scale <= 0) {
                FC_THROWM(Base::ValueError, "a strip's scale is above 0");
            }
        }
        else if (key == "repeat") {
            strip.repeat = std::max(1, static_cast<int>(Py::Long(v)));
        }
        else if (key == "reverse") {
            strip.reverse = PyObject_IsTrue(v.ptr()) != 0;
        }
        else {
            FC_THROWM(Base::TypeError, "no strip option '" << key << "'");
        }
    }
}

Animation* childOf(Animation* anim, PyObject* obj)
{
    App::DocumentObject* o = nullptr;
    if (PyObject_TypeCheck(obj, &DocumentObjectPy::Type)) {
        o = static_cast<DocumentObjectPy*>(obj)->getDocumentObjectPtr();
    }
    else if (PyUnicode_Check(obj)) {
        o = anim->getDocument()->getObject(Base::pyUtf8(obj));
    }
    auto child = freecad_dynamic_cast<Animation>(o);
    if (!child) {
        FC_THROWM(Base::TypeError, "an Animation, or its name, expected");
    }
    return child;
}

}  // namespace

PyObject* AnimationPy::addStrip(PyObject* args, PyObject* kwds)
{
    PyObject* obj;
    if (!PyArg_ParseTuple(args, "O", &obj)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        AnimationStrip strip;
        stripOptions(kwds, strip);
        int id = anim->addStrip(childOf(anim, obj), strip);
        return Py::new_reference_to(Py::String(anim->Tracks.getTrack(id)->pathString()));
    }
    PY_CATCH
}

PyObject* AnimationPy::setStrip(PyObject* args, PyObject* kwds)
{
    PyObject* obj;
    if (!PyArg_ParseTuple(args, "O", &obj)) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        auto child = childOf(anim, obj);
        int id = trackOfPath(anim, ("Strip:" + std::string(child->getNameInDocument())).c_str(),
                             false);
        AnimationTrack t = *anim->Tracks.getTrack(id);
        stripOptions(kwds, t.strip);
        if (!(t == *anim->Tracks.getTrack(id))) {
            anim->Tracks.setTrackOptions(id, t);
        }
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::strips(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        Py::List list;
        for (auto& span : anim->stripSpans()) {
            auto t = anim->Tracks.getTrack(span.track);
            Py::Dict d;
            d.setItem("Path", Py::String(t->pathString()));
            d.setItem("Child", Py::String(t->strip.child));
            d.setItem("Start", Py::String(toString(t->strip.start)));
            d.setItem("Offset", Py::Float(t->strip.offset));
            d.setItem("Scale", Py::Float(t->strip.scale));
            d.setItem("Repeat", Py::Long(t->strip.repeat));
            d.setItem("Reverse", Py::Boolean(t->strip.reverse));
            d.setItem("Blend", Py::String(toString(t->strip.blend)));
            d.setItem("Begin", Py::Float(span.start));
            d.setItem("End", Py::Float(span.end));
            list.append(d);
        }
        return Py::new_reference_to(list);
    }
    PY_CATCH
}

PyObject* AnimationPy::clickPoints(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        Py::List list;
        for (double t : getAnimationPtr()->clickPoints()) {
            list.append(Py::Float(t));
        }
        return Py::new_reference_to(list);
    }
    PY_CATCH
}

PyObject* AnimationPy::activate(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->activate();
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::stop(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        auto anim = getAnimationPtr();
        if (anim->Active.getValue()) {
            anim->Active.setValue(false);  // puts the rest values back
        }
        else {
            anim->deactivate(true);
        }
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::showAt(PyObject* args)
{
    double t = 0;
    if (!PyArg_ParseTuple(args, "d", &t)) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->showAt(t);
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::settle(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->settle();
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::evaluate(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->evaluate();
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::cacheInfo(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        auto info = getAnimationPtr()->cacheInfo();
        Py::Dict dict;
        Py::List times;
        for (double t : info.times) {
            times.append(Py::Float(t));
        }
        Py::List disk;
        for (double t : info.onDisk) {
            disk.append(Py::Float(t));
        }
        dict.setItem("Times", times);
        dict.setItem("OnDisk", disk);
        dict.setItem("Bytes", Py::Long(static_cast<long>(info.bytes)));
        dict.setItem("DiskBytes", Py::Long(static_cast<long>(info.diskBytes)));
        dict.setItem("Stored", Py::Long(info.stored));
        dict.setItem("Replayed", Py::Long(info.replayed));
        dict.setItem("Spilled", Py::Long(info.spilled));
        dict.setItem("Loaded", Py::Long(info.loaded));
        dict.setItem("Prepared", Py::Long(info.prepared));
        dict.setItem("StringsById", Py::Long(info.byId));
        dict.setItem("StringsByContent", Py::Long(info.byContent));
        dict.setItem("Deferred", Py::Long(info.deferred));
        dict.setItem("Settled", Py::Long(info.settled));
        dict.setItem("Owed", Py::Long(static_cast<long>(info.owed)));
        return Py::new_reference_to(dict);
    }
    PY_CATCH
}

PyObject* AnimationPy::clearCache(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->clearCache();
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::prepareFrames(PyObject* args, PyObject* kwds)
{
    PyObject* pyTimes = Py_None;
    PyObject* force = Py_False;
    static const std::array<const char*, 3> kwlist {"times", "force", nullptr};
    if (!Base::Wrapped_ParseTupleAndKeywords(args, kwds, "|OO!", kwlist, &pyTimes, &PyBool_Type,
                                             &force)) {
        return nullptr;
    }
    PY_TRY
    {
        std::vector<double> times;
        if (pyTimes != Py_None) {
            Py::Sequence seq(pyTimes);
            for (Py::Sequence::iterator it = seq.begin(); it != seq.end(); ++it) {
                times.push_back(static_cast<double>(Py::Float(*it)));
            }
            if (times.empty()) {
                return Py::new_reference_to(Py::Long(0));
            }
        }
        int n = getAnimationPtr()->prepareFrames(times, PyObject_IsTrue(force) != 0);
        return Py::new_reference_to(Py::Long(n));
    }
    PY_CATCH
}

PyObject* AnimationPy::stopWorkers(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        getAnimationPtr()->stopWorkers();
        Py_Return;
    }
    PY_CATCH
}

PyObject* AnimationPy::workerInfo(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        auto info = getAnimationPtr()->workerInfo();
        Py::Dict dict;
        Py::List busy;
        for (double t : info.busy) {
            busy.append(Py::Float(t));
        }
        dict.setItem("Running", Py::Boolean(info.running));
        dict.setItem("Workers", Py::Long(info.workers));
        dict.setItem("Limit", Py::Long(info.limit));
        dict.setItem("Queued", Py::Long(static_cast<long>(info.queued)));
        dict.setItem("Busy", busy);
        dict.setItem("Prepared", Py::Long(info.prepared));
        dict.setItem("Failed", Py::Long(info.failed));
        dict.setItem("Resident", Py::Long(static_cast<long>(info.resident)));
        dict.setItem("Reason", Py::String(info.reason));
        return Py::new_reference_to(dict);
    }
    PY_CATCH
}

PyObject* AnimationPy::waitWorkers(PyObject* args)
{
    double seconds = -1;
    if (!PyArg_ParseTuple(args, "|d", &seconds)) {
        return nullptr;
    }
    PY_TRY
    {
        // With the lock held: a frame taken in may push another out to
        // disk, and a Python value is written with Python
        bool done = getAnimationPtr()->waitWorkers(seconds);
        return Py::new_reference_to(Py::Boolean(done));
    }
    PY_CATCH
}

PyObject* AnimationPy::writeFrame(PyObject* args)
{
    long index = 0;
    const char* file = nullptr;
    const char* tables = nullptr;
    PyObject* hints = nullptr;
    if (!PyArg_ParseTuple(args, "lss|O!", &index, &file, &tables, &PyDict_Type, &hints)) {
        return nullptr;
    }
    PY_TRY
    {
        std::map<std::string, std::string> display;
        if (hints) {
            Py::Dict dict(hints);
            for (auto item : dict) {
                display[Py::String(item.first).as_std_string("utf-8")] =
                    Py::String(item.second).as_std_string("utf-8");
            }
        }
        auto written = getAnimationPtr()->writeFrame(index, file, tables, display);
        Py::Dict dict;
        dict.setItem("Bytes", Py::Long(static_cast<long>(written.bytes)));
        dict.setItem("Cost", Py::Float(written.cost));
        dict.setItem("Table", Py::String(written.table));
        dict.setItem("Resident", Py::Long(static_cast<long>(written.resident)));
        return Py::new_reference_to(dict);
    }
    PY_CATCH
}

PyObject* AnimationPy::frames(PyObject* args)
{
    if (!PyArg_ParseTuple(args, "")) {
        return nullptr;
    }
    PY_TRY
    {
        Py::List list;
        for (double t : getAnimationPtr()->frames()) {
            list.append(Py::Float(t));
        }
        return Py::new_reference_to(list);
    }
    PY_CATCH
}

PyObject* AnimationPy::getCustomAttributes(const char*) const
{
    return nullptr;
}

int AnimationPy::setCustomAttributes(const char*, PyObject*)
{
    return 0;
}
