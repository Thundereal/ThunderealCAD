// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_COMMANDEXTENSIONDIMS_H
#define TECHDRAWGUI_COMMANDEXTENSIONDIMS_H

#include <vector>

namespace TechDraw
{
class DrawViewDimension;
class ReferenceEntry;
}// namespace TechDraw

namespace TechDrawGui
{
// What the extension commands make, with no transaction of their own: the
// smart Dimension tool makes them in its own (register 541, upstream 26.3).

//! the length of the edge \a ref names, between two cosmetic vertexes at its
//! ends; null where it names no edge
TechDraw::DrawViewDimension* makeArcLengthDimension(const TechDraw::ReferenceEntry& ref);
std::vector<TechDraw::DrawViewDimension*>
makeObliqueChainDimension(const std::vector<TechDraw::ReferenceEntry>& refs);
std::vector<TechDraw::DrawViewDimension*>
makeObliqueCoordDimension(const std::vector<TechDraw::ReferenceEntry>& refs);
}// namespace TechDrawGui

#endif// TECHDRAWGUI_COMMANDEXTENSIONDIMS_H
