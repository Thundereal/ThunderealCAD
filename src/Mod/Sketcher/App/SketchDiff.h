// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef SKETCHER_SKETCHDIFF_H
#define SKETCHER_SKETCHDIFF_H

#include <string>
#include <vector>

#include <Mod/Sketcher/SketcherGlobal.h>

namespace Part
{
class Geometry;
}

namespace Sketcher
{

class Constraint;

/** Two states of one sketch, compared thing by thing (docs/ConstraintIds.md,
 * "Comparing two states"): what was added, removed, changed, and what is
 * the same.
 *
 * Geometry is matched by its id (GeometryFacade::getId), external geometry
 * by its own, constraints by Constraint::Id. What a constraint refers to is
 * compared by the ids of the geometry it names, not by the places in the
 * list: deleting a line renumbers the GeoIds of every constraint after it,
 * and changes none of them.
 *
 * A state saved before constraints had ids reads them as 0. Its
 * constraints are numbered 1, 2, ... in list order, as the sketch numbers
 * them when it reads such a file, and matched by that; `constraintsByOrder`
 * says so, for the user to be told.
 *
 * Nothing here belongs to a document: the lists are read, not kept.
 */
class SketcherExport SketchDiff
{
public:
    /// One state: the lists as a sketch holds them. `external` is
    /// ExternalGeo, the two axes first; it may be empty. Constraints read
    /// into a list on no sketch are its getValuesForce(): its getValues()
    /// is empty, since it has no geometry to check them against.
    struct State
    {
        std::vector<const Part::Geometry*> geometry;
        std::vector<const Part::Geometry*> external;
        std::vector<const Constraint*> constraints;
    };

    enum class Change
    {
        Same,
        Added,
        Removed,
        Changed,
    };

    /// One thing of the sketch, in both states where it is in both
    struct Item
    {
        Change change {Change::Same};
        /// Its id, as matched
        long id {0};
        /// Its place in each list; -1 where it is not in that state
        int before {-1};
        int after {-1};
        /// Of a changed one, what differs: "type", "shape", "construction",
        /// "blocked", "role", "source", "value", "name", "driving",
        /// "active", "references"
        std::vector<std::string> what;
    };

    struct SketcherExport Result
    {
        std::vector<Item> geometry;
        std::vector<Item> external;
        std::vector<Item> constraints;
        /// A state had no saved constraint ids: they were matched by order
        bool constraintsByOrder {false};
        /// A state had geometry without an id: geometry was matched by order
        bool geometryByOrder {false};

        /// How many of `items` are `change`
        static int count(const std::vector<Item>& items, Change change);
        /// Whether nothing differs
        bool same() const;
    };

    /// Compare state `a`, the earlier, with `b`
    static Result compare(const State& a, const State& b);

    /// The word for a change, as Python reads it: "same", "added",
    /// "removed", "changed"
    static const char* name(Change change);
};

}  // namespace Sketcher

#endif  // SKETCHER_SKETCHDIFF_H
