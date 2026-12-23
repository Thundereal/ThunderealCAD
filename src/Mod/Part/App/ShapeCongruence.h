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

#ifndef PART_SHAPECONGRUENCE_H
#define PART_SHAPECONGRUENCE_H

#include <cstddef>
#include <memory>
#include <unordered_map>
#include <vector>

#include <TopoDS_Shape.hxx>
#include <gp_Trsf.hxx>

#include <Mod/Part/PartGlobal.h>

namespace Part
{

/** The shapes a save has already written, indexed so that a part which is
 * another part moved can be recognized as one.
 *
 * Content addressing shares parts whose bytes match, and sec 12.2's location
 * canonicalization takes care of a placement carried *beside* the geometry. An
 * exporter that multiplies the placement *into* the coordinates defeats both:
 * on the assembly this was measured against, 10872 distinct contents are 1446
 * distinct shapes, and the storage pays for all 10872
 * (docs/SharedShapeStorage.md sec 12.9).
 *
 * *** What this does NOT do is compare encodings. Two independently computed
 * copies of one part do not hold the same numbers -- not the same count of
 * them, even, since two projections of one curve can carry different poles and
 * knots -- while agreeing to 5e-12 in absolute terms, far inside
 * Precision::Confusion (sec 12.11). So the comparison is geometric throughout:
 * a cheap signature proposes, and a recovered motion verified point by point
 * decides.
 *
 * The correspondence is taken from the sub-shape maps in index order, which is
 * what makes this safe for more than geometry: the borrowing object keeps its
 * own element map, and those names resolve through sub-shape indices. Two
 * instances whose topology is ordered differently simply fail to match and are
 * written out in full.
 */
class PartExport CongruenceIndex
{
public:
    /// What was found: the caller's own key for the shape already stored, and
    /// the rigid motion that takes that shape to the one asked about.
    struct Match
    {
        int slot = 0;
        gp_Trsf motion;
        /// The stored shape matched, which \a slot names.
        TopoDS_Shape with;
    };

    /** Length, area and volume, which no rigid motion changes.
     *
     * Computed once per shape and only when a bucket actually proposes
     * something, because they are the expensive part of this. They are what
     * stands between sharing and a shape whose corners agree while its faces
     * do not -- transformGeometry() produces exactly that, approximating an
     * exact cylinder with a spline that keeps every vertex and every edge
     * midpoint and moves the volume by a part in a thousand.
     */
    struct Invariants
    {
        /// shapeCongruenceKey(), which no rigid motion changes either.
        std::size_t key = 0;
        bool keyKnown = false;
        double length = 0.;
        double area = 0.;
        double volume = 0.;
        bool lengthKnown = false;
        bool areaKnown = false;
        bool volumeKnown = false;
        /// What integrating the area or the volume crosses (integrationSpans()),
        /// which is what either costs
        std::size_t spans = 0;
        bool spansKnown = false;
    };

    /** Look for a shape congruent to \a shape among those added.
     *
     * Answers false unless a stored shape can be mapped onto \a shape by a
     * rigid motion that every vertex and every edge midpoint agrees with, in
     * sub-shape index order. A mirrored instance is not a rigid motion and is
     * refused rather than counted.
     *
     * \a own, when given, holds \a shape's invariants from one find to the
     * next: a property keeps them while its shape does not change, so a
     * save of a shape it saved before computes none of them
     * (docs/TransactionLogJournal.md sec 38.11). \a last, when given, is the match
     * the previous find of the same shape made: if the shape it matched is
     * stored again, the motion to it is the one found then.
     */
    bool find(const TopoDS_Shape& shape, Match& match, Invariants* own = nullptr,
              const Match* last = nullptr) const;

    /** Remember \a shape under the caller's \a slot.
     *
     * \a kept, when given, is where the caller keeps \a shape's invariants
     * across saves -- the \a own it passes to find(). The entry computes
     * into it, so a stored shape that is the same as at the last save is
     * not integrated again when a later shape compares against it: on a
     * snapshot after a one-property edit of scanner.FCStd that was 72% of
     * the snapshot (docs/WorkerProcess.md sec 22).
     */
    void add(const TopoDS_Shape& shape, int slot, std::shared_ptr<Invariants> kept = {});

    void clear();

    std::size_t size() const
    {
        return _count;
    }

    /** The index for the save in progress.
     *
     * Keyed on the generation for the same reason the owner table is: the
     * count is process-wide, so every save of every document gets its own, and
     * an index cannot survive into a save it was not built for. It holds
     * shapes, which the document owns anyway for the length of a save; they
     * are dropped when the next save clears it.
     */
    static CongruenceIndex* forSave(std::uint64_t generation);

    /** What has been computed in this process, never reset: the keys and
     * the invariants. A save of shapes saved before computes none of them
     * (docs/WorkerProcess.md sec 22); Python `Part.congruenceWork()`.
     */
    struct Work
    {
        std::size_t keys = 0;
        std::size_t lengths = 0;
        std::size_t areas = 0;
        std::size_t volumes = 0;
        /// Shapes not integrated, so written unshared: too costly to
        /// integrate at all, or the save's budget for it spent (affordable())
        std::size_t refused = 0;
    };
    static Work work();

    /** What integrating \a shape's area or volume crosses: per face, the knot
     * spans of its surface and of its boundary's curves.
     *
     * The Gauss integration of BRepGProp takes its points per span, so this is
     * what it costs, read off the geometry without integrating: about 2-3 ms a
     * span here. A fillet of pipe.FCStd -- a surface of 5001 knots, degree 14,
     * 65390 poles -- crosses some 15000, and took 50 s for its area and as
     * much again for its volume; a box crosses a few dozen.
     */
    static std::size_t integrationSpans(const TopoDS_Shape& shape);

private:

    struct Entry
    {
        TopoDS_Shape shape;
        int slot = 0;
        /// Never null: the caller's kept ones, or the entry's own.
        std::shared_ptr<Invariants> invariants;
    };

    /** The two invariants, each computed on the first question that needs it.
     *
     * Separately, because the volume is only ever asked for once the area has
     * already matched, and on the assembly of sec 12.12 the area alone settles
     * most of it: computing both together spent 9.4s answering questions
     * nobody asked. Each is still computed at most once per shape.
     */
    static double lengthOf(const TopoDS_Shape& shape, Invariants& cache);
    std::size_t keyOf(const TopoDS_Shape& shape, Invariants* cache) const;
    static double areaOf(const TopoDS_Shape& shape, Invariants& cache);
    static double volumeOf(const TopoDS_Shape& shape, Invariants& cache);

    /** Whether \a shape's invariants may still be integrated in this save
     *
     * Not when its integration alone crosses more than DedupCongruentSpans
     * spans (one integration cannot be stopped once started), nor once this
     * save has spent DedupCongruentSeconds on integrating: a search whose gain
     * is some bytes must not make a save -- or the snapshot a document's open
     * takes, which is one -- cost minutes (smoke corpus 2026-11-27, B4). A
     * shape refused for the budget is integrated by a later save: what a save
     * does integrate is kept with the shape, so the budget moves on.
     */
    bool affordable(const TopoDS_Shape& shape, Invariants& cache) const;

    std::size_t _spanLimit = 2000;
    double _secondsLimit = 10.;

    /** What a save spent here, reported when the index is dropped.
     *
     * This costs a document's save real time -- 17s of it on the assembly of
     * sec 12.12 -- and the three parts of it answer to different fixes, so
     * the breakdown is worth carrying rather than re-deriving with a profiler
     * every time the question comes up. Written at log level `Congruence`.
     */
    struct Cost
    {
        std::size_t keys = 0;
        std::size_t finds = 0;
        std::size_t candidates = 0;
        std::size_t motions = 0;
        std::size_t matches = 0;
        std::size_t refused = 0;
        double keySeconds = 0.;
        double invariantSeconds = 0.;
        double motionSeconds = 0.;
    };
    void report() const;

    std::unordered_map<std::size_t, std::vector<Entry>> _buckets;
    std::size_t _count = 0;
    mutable Cost _cost;
};

/** The rigid motion taking \a from onto \a to, if there is one.
 *
 * Exposed for its own sake: this is the whole of what makes sharing a moved
 * part sound, and it is what the tests are pointed at. The correspondence is
 * by sub-shape index, the motion is built from three spread vertices and then
 * checked against every vertex and two points of every edge, and a reflection is
 * rejected on the determinant rather than being allowed to pass as a rotation.
 * Two shapes are not one moved where a face looks to the other side or an edge
 * runs the other way.
 */
PartExport bool recoverShapeMotion(const TopoDS_Shape& from,
                                   const TopoDS_Shape& to,
                                   gp_Trsf& motion);

/** A key that a rigid motion cannot change.
 *
 * Sub-shape counts and a coarsely quantized spectrum of vertex distances from
 * the centroid. Coarse deliberately: a bucket that splits costs a sharing
 * opportunity, which is nothing, while the verification behind it is what
 * costs if it is wrong. Answers 0 for a shape too small or too degenerate to
 * be worth proposing.
 */
PartExport std::size_t shapeCongruenceKey(const TopoDS_Shape& shape);

}  // namespace Part

#endif  // PART_SHAPECONGRUENCE_H
