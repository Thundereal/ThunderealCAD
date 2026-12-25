// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#include <memory>

#include <TopoDS_Shape.hxx>

#include <App/Document.h>
#include <App/PropertyLinks.h>
#include <Base/Tools.h>

#include "Annotation.h"
#include "AnnotationSet.h"
#include "ElementReference.h"
#include "TolerancedFeature.h"

using namespace PMI;

const char* Annotation::StateEnums[] = {"Ok", "Remapped", "Broken", "Invalid", nullptr};

PROPERTY_SOURCE_ABSTRACT(PMI::Annotation, App::DocumentObject)

Annotation::Annotation()
{
    // Not an output: what depends on this object sees its state change
    ADD_PROPERTY_TYPE(Condition, (0L), "PMI", App::Prop_None,
                      "Ok; Remapped (found again by its naming history or its exact geometry, "
                      "look at it); Broken (what it refers to is missing); Invalid (its "
                      "values do not make sense)");
    Condition.setEnums(StateEnums);
    ADD_PROPERTY_TYPE(ConditionMessage, (""), "PMI",
                      App::PropertyType(App::Prop_Output | App::Prop_ReadOnly),
                      "Why the state is what it is");
}

void Annotation::setupObject()
{
    App::DocumentObject::setupObject();
    enforceRecompute();
}

AnnotationSet* Annotation::getSet() const
{
    for (auto obj : getInList()) {
        if (auto set = freecad_cast<AnnotationSet*>(obj)) {
            if (set->hasObject(this)) {
                return set;
            }
        }
    }
    return nullptr;
}

void Annotation::setState(StateValue state, const std::string& message)
{
    Base::StateLocker guard(_settingState);
    if (Condition.getValue() != state) {
        Condition.setValue(static_cast<long>(state));
    }
    if (ConditionMessage.getStrValue() != message) {
        ConditionMessage.setValue(message);
    }
}

std::vector<App::DocumentObject*> Annotation::legacyFeatures() const
{
    auto prop = const_cast<Annotation*>(this)->legacyFeatureProperty();
    if (auto link = freecad_cast<App::PropertyLink*>(prop)) {
        return link->getValue() ? std::vector<App::DocumentObject*> {link->getValue()}
                                : std::vector<App::DocumentObject*>();
    }
    if (auto list = freecad_cast<App::PropertyLinkList*>(prop)) {
        return list->getValues();
    }
    return {};
}

namespace
{
void take(ReferenceSide& side, const TolerancedFeature& feature)
{
    side.take(feature.References, feature.Kind, feature.SavedGeometry, feature.SavedNames,
              feature.Condition, feature.ConditionMessage);
}
}  // namespace

void Annotation::followLegacyFeatures()
{
    Base::StateLocker guard(_resolving);
    const auto old = legacyFeatures();
    for (std::size_t i = 0; i < _sides.size(); ++i) {
        auto feature = i < old.size() ? freecad_cast<TolerancedFeature*>(old[i]) : nullptr;
        if (feature) {
            take(*_sides[i], *feature);
        }
        else {
            _sides[i]->clear();
        }
    }
}

bool Annotation::adoptLegacyFeatures()
{
    auto prop = legacyFeatureProperty();
    if (!prop || legacyFeatures().empty()) {
        return false;
    }
    followLegacyFeatures();
    // Let go of: the objects are no part of it any more
    Base::StateLocker guard(_adopting);
    Base::StateLocker resolving(_resolving);
    if (auto link = freecad_cast<App::PropertyLink*>(prop)) {
        link->setValue(nullptr);
    }
    else if (auto list = freecad_cast<App::PropertyLinkList*>(prop)) {
        list->setValues(std::vector<App::DocumentObject*>());
    }
    return true;
}

void Annotation::resolveReferences()
{
    if (_sides.empty()) {
        return;
    }
    Base::StateLocker guard(_resolving);
    const auto old = legacyFeatures();
    for (std::size_t i = 0; i < _sides.size(); ++i) {
        // A Feature object of this session found them itself, recomputed
        // before this
        auto feature = i < old.size() ? freecad_cast<TolerancedFeature*>(old[i]) : nullptr;
        if (feature) {
            take(*_sides[i], *feature);
        }
        else if (!old.empty()) {
            _sides[i]->clear();
        }
        else {
            _sides[i]->resolve();
        }
    }
}

bool Annotation::setStateOfReferences()
{
    // Missing before unsuitable before found again otherwise
    auto rank = [](long state) {
        return state == Broken ? 3 : state == Invalid ? 2 : state == Remapped ? 1 : 0;
    };
    const ReferenceSide* worst = nullptr;
    for (auto side : _sides) {
        if (side->active() && rank(side->Condition.getValue())
            > (worst ? rank(worst->Condition.getValue()) : 0)) {
            worst = side;
        }
    }
    if (!worst) {
        return false;
    }
    const std::string message = worst->Message.getStrValue();
    switch (worst->Condition.getValue()) {
        case Broken:
            setState(Broken, "its feature is broken: " + message);
            break;
        case Invalid:
            setState(Invalid, message);
            break;
        default:
            setState(Remapped, message);
            break;
    }
    return true;
}

void Annotation::restoreReferences()
{
    if (_restored || _sides.empty()) {
        return;
    }
    _restored = true;
    // The shapes are not saved: made again from what was, so the check and
    // what measures them have their geometry before the first recompute
    bool touched = isTouched();
    try {
        if (legacyFeatureProperty() && !legacyFeatures().empty()) {
            // A file from before: as its Feature objects are, for whatever
            // reads this before the read is over. Taken over for good then
            // (adoptLegacyFeatures()), not here: a link set while the
            // document is read searches for an element that is missing,
            // and under this annotation's name the part answers from a
            // shape it kept for another -- a lost reference came back on
            // the face that has its number now
            followLegacyFeatures();
        }
        else {
            Base::StateLocker guard(_resolving);
            for (auto side : _sides) {
                // On nothing, there is nothing of it: as when it is computed
                if (!side->References.getValues().empty()) {
                    side->reference.deriveFromSaved(false);
                }
            }
        }
    }
    catch (...) {
    }
    if (!touched) {
        purgeTouched();
    }
}

void Annotation::onDocumentRestored()
{
    // How a STEP file grouped its shapes (StepImport) is no property a user reads: hidden
    // where it is made, and here in a document saved while it was shown. As it is read, the
    // document is not changed by it
    if (auto aspects = getPropertyByName("StepAspects")) {
        aspects->setStatus(App::Property::Hidden, true);
    }
    restoreReferences();
    _restored = false;
    App::DocumentObject::onDocumentRestored();
}

void Annotation::onChanged(const App::Property* prop)
{
    const bool transacting = getDocument() && getDocument()->isPerformingTransaction();
    for (auto side : _sides) {
        if (prop == &side->SavedGeometry && transacting) {
            setStatus(App::PendingTransactionUpdate, true);
        }
    }
    if (prop && prop == legacyFeatureProperty() && !_adopting && !isRestoring() && !transacting) {
        followLegacyFeatures();
    }
    // Said to be right by the user: what was found again otherwise is taken
    // as found (docs/GDandT.md sec 7)
    if (prop == &Condition && !_settingState && !isRestoring() && !transacting
        && Condition.getValue() == Ok) {
        Base::StateLocker guard(_resolving);
        for (auto side : _sides) {
            if (side->Condition.getValue() == Remapped) {
                side->Condition.setValue(static_cast<long>(Ok));
                side->Message.setValue("");
            }
        }
    }
    App::DocumentObject::onChanged(prop);
}

void Annotation::put(ReferenceSide& side, App::DocumentObject* part,
                     const std::vector<std::string>& subs, long kind)
{
    side.Kind.setValue(kind);
    if (part) {
        side.References.setValue(part, subs);
    }
    else if (!side.References.getValues().empty()) {
        side.References.setValues(std::vector<App::DocumentObject*>(), std::vector<std::string>());
    }
    // Picked anew: there is nothing these were found as before, which a name
    // other than the one kept would be taken for
    if (!side.SavedNames.getValues().empty()) {
        side.SavedNames.setValues(std::vector<std::string>());
    }
    if (!side.SavedGeometry.getShape().isNull()) {
        side.SavedGeometry.setValue(TopoDS_Shape());
    }
}

bool Annotation::reattach(std::size_t side, App::DocumentObject* part,
                          const std::vector<std::string>& subs, const std::vector<long>& kinds,
                          std::string& why)
{
    if (side >= _sides.size() || !part || subs.empty() || kinds.empty()) {
        why = "nothing to put it on";
        return false;
    }
    ReferenceSide& s = *_sides[side];
    const Kept was = keptProperties();
    const bool invalid = getState() == Invalid;
    gp_Dir before;
    const bool known = way(before);
    // Held by an older version's Feature object: that is what it would be on
    // again at the next recompute
    adoptLegacyFeatures();

    for (long kind : kinds) {
        put(s, part, subs, kind);
        recomputeFeature();
        if (s.Condition.getValue() == Ok && !suits(why)) {
            continue;
        }
        if (s.Condition.getValue() == Ok && (invalid || getState() != Invalid)) {
            if (placedAnew(known ? &before : nullptr)) {
                recomputeFeature();
            }
            return true;
        }
        why = s.Condition.getValue() != Ok ? s.Message.getStrValue()
                                           : ConditionMessage.getStrValue();
    }

    // None suits: as it was
    putBack(was);
    return false;
}

Annotation::Kept Annotation::keptProperties() const
{
    Kept kept;
    std::vector<App::Property*> props;
    getPropertyList(props);
    kept.properties.reserve(props.size());
    for (auto prop : props) {
        const char* name = prop->getName();
        if (name) {
            kept.properties.emplace_back(name, std::shared_ptr<App::Property>(prop->Copy()));
        }
    }
    kept.touched = isTouched();
    return kept;
}

void Annotation::putBack(const Kept& kept)
{
    {
        // Nothing of it an edit
        Base::StateLocker guard(_resolving);
        for (auto& [name, was] : kept.properties) {
            auto prop = getPropertyByName(name.c_str());
            if (prop && was && prop->getTypeId() == was->getTypeId() && !prop->isSame(*was)) {
                prop->Paste(*was);
            }
        }
        for (auto each : _sides) {
            each->reference.deriveFromSaved(true);
        }
    }
    if (!kept.touched) {
        purgeTouched();
    }
}

void Annotation::onUndoRedoFinished()
{
    App::DocumentObject::onUndoRedoFinished();
    if (_sides.empty()) {
        return;
    }
    // The part is as it was, and nothing is recomputed for it: what is
    // edited next was measured on the faces of the change undone. The shape
    // came back by itself
    bool touched = isTouched();
    {
        Base::StateLocker guard(_resolving);
        for (auto side : _sides) {
            side->reference.deriveFromSaved(true);
        }
    }
    if (!touched) {
        purgeTouched();
    }
}
