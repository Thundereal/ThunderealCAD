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

#ifndef PMI_ANNOTATION_H
#define PMI_ANNOTATION_H

#include <string>
#include <vector>

#include <App/DocumentObject.h>
#include <App/PropertyStandard.h>

#include <Mod/PMI/PMIGlobal.h>

namespace PMI
{

class AnnotationSet;
struct ReferenceSide;

/** What every PMI object shares: the set it is in, and its state.
 *
 * A PMI object never fails a recompute: a tolerance on a face that went is
 * an annotation to look at, not a broken document (docs/GDandT.md sec 7).
 * What is wrong with it is said by Condition and ConditionMessage instead, which
 * the check (sec 8) and the view read.
 */
class PMIExport Annotation: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMI::Annotation);

public:
    Annotation();

    enum StateValue
    {
        Ok,
        /// Found again, but not by name (by history or geometry): look at it
        Remapped,
        /// What it refers to is gone; kept where it was until reattached
        Broken,
        /// Its own values do not make sense (sec 8)
        Invalid,
    };

    /// Not State: that name is every object's status list in Python
    App::PropertyEnumeration Condition;
    App::PropertyString ConditionMessage;

    /// The set this object is in, or null
    AnnotationSet* getSet() const;

    StateValue getState() const
    {
        return static_cast<StateValue>(Condition.getValue());
    }
    void setState(StateValue state, const std::string& message = std::string());

    static const char* StateEnums[];

    /** What it is on (docs/GDandT.md sec 4.2): none, one side, or the two of
     * a distance or an angle. Each is a ReferenceSide, a member of its class
     * with properties of its own: the annotation holds what it is on itself.
     */
    const std::vector<ReferenceSide*>& referenceSides() const
    {
        return _sides;
    }
    /** The link to Feature objects (PMI::TolerancedFeature) a file from
     * before that has, one object for each side: hidden and never saved.
     * Read from such a file, what its objects hold is taken over and the
     * link emptied (adoptLegacyFeatures(), once the read is over: as the
     * objects have it, a missing element still marked). Set in a session -- what
     * PMI.feature() made -- the sides follow those objects for as long as it
     * is set. Null for a class that never had one.
     */
    virtual App::Property* legacyFeatureProperty()
    {
        return nullptr;
    }
    /** Its side \a side put on the elements \a subs of \a part: the
     * user's own act, which a recompute never is -- that keeps a lost
     * reference where it was (docs/GDandT.md sec 7). Of \a kinds, in order,
     * the first is taken that can be made of the elements and does not
     * leave the annotation invalid; it is then recomputed. False with
     * \a why if none can, and then every property of the annotation is as it
     * was before the call.
     */
    bool reattach(std::size_t side, App::DocumentObject* part,
                  const std::vector<std::string>& subs, const std::vector<long>& kinds,
                  std::string& why);
    /// The objects that link holds, in the order of the sides
    std::vector<App::DocumentObject*> legacyFeatures() const;
    /// What the old link's objects hold taken over, and the link emptied;
    /// false if it held none
    bool adoptLegacyFeatures();

protected:
    /// A new annotation is recomputed once even with nothing of its own
    /// touched: the recompute skips such an object (OptimizeRecompute)
    void setupObject() override;
    void onChanged(const App::Property* prop) override;
    void onDocumentRestored() override;
    void onUndoRedoFinished() override;

    /// By PMI_ADD_REFERENCE_SIDE, in the constructor
    void addReferenceSide(ReferenceSide* side)
    {
        _sides.push_back(side);
    }
    /// What each side refers to found again: first thing in execute()
    void resolveReferences();
    /// Whether that is going on, or one of the other ways the annotation
    /// writes its sides' properties and the old link itself: not edited
    bool resolvingReferences() const
    {
        return _resolving;
    }
    /// The state its sides leave it in where one is not simply found --
    /// missing, not what its kind needs, found again otherwise -- and true;
    /// else nothing set
    bool setStateOfReferences();
    /// The sides made again of what the file has, before the first
    /// recompute. Done by onDocumentRestored(); a class that reads its sides
    /// in its own calls it first
    void restoreReferences();

private:
    /// The sides as the old link's objects are
    void followLegacyFeatures();

    std::vector<ReferenceSide*> _sides;
    bool _resolving = false;
    bool _restored = false;
    bool _settingState = false;
    bool _adopting = false;
};

}  // namespace PMI

#endif  // PMI_ANNOTATION_H
